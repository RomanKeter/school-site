"""Сборщик миссии дня (FR-MIS-1) + диагностика + interleaving в блоке повторения."""
from __future__ import annotations

import datetime as dt

from django.db import transaction
from django.utils import timezone

from apps.content.models import Exercise, Skill, Subject, VocabularyWord
from apps.learning.models import AssignedSkill, Block, DiagnosticResult, SkillMastery
from apps.learning import mastery as mastery_mod
from apps.srs import services as srs_svc
from apps.srs.interleave import interleave

from .models import DailyMission

TARGET = 15 * 60  # секунд


def _skills_for(child, subject_code: str):
    return list(
        Skill.objects.filter(topic__unit__subject__code=subject_code, status="published")
        .select_related("topic__unit__subject")
        .order_by("topic__unit__order", "topic__order", "order")
    )


def current_skill(child, subject_code: str):
    """Следующий незакрытый навык с учётом prerequisites, диагностики и знакомых тем."""
    from apps.learning.known import known_skill_ids, prereq_status

    skills = _skills_for(child, subject_code)
    masteries = {m.skill_id: m for m in SkillMastery.objects.filter(child=child, skill__in=skills)}
    known = known_skill_ids(child)
    for sk in skills:
        m = masteries.get(sk.id)
        status = m.status if m else "not_started"
        if status == "mastered" or sk.id in known or (m and m.lessons_done and sk.worked_example.get("textbook")):
            continue
        # prerequisites
        prereqs = list(sk.prerequisites.all())
        ok = True
        for p in prereqs:
            pm = masteries.get(p.id)
            if not mastery_mod.is_unlocked([prereq_status(pm, p.id in known)]):
                ok = False
                break
        if not ok:
            continue
        if m and mastery_mod.is_frustrated(m.last_window or [], m.lessons_done):
            # вернуть prerequisite
            if prereqs:
                return prereqs[0]
        return sk
    return skills[-1] if skills else None


def _lesson_queue(skill, level=1):
    """Структура урока 4.3 упрощённо: worked → guided×2 → solo×4."""
    exs = list(Exercise.objects.filter(skill=skill, status="published").order_by("difficulty", "id"))
    if not exs:
        return []
    if skill.worked_example.get("textbook"):
        # A mission is a short selection from the paragraph. The map opens all its numbers.
        marked = [ex for ex in exs if ex.type != "notebook"]
        selected = sorted((marked + [ex for ex in exs if ex.type == "notebook"])[:4], key=lambda ex: ex.id)
        return [{"t": "worked", "skill": skill.id}] + [
            {"t": "ex", "id": ex.id, "stage": "solo"} for ex in selected
        ]
    by_diff = {}
    for e in exs:
        by_diff.setdefault(e.difficulty, []).append(e)
    q = [{"t": "worked", "skill": skill.id}]
    guided = (by_diff.get(1) or by_diff.get(2) or exs)[:2]
    for e in guided:
        q.append({"t": "ex", "id": e.id, "stage": "guided"})
    solo_pool = by_diff.get(level) or by_diff.get(min(by_diff)) or exs
    for e in solo_pool[:4]:
        q.append({"t": "adaptive", "skill": skill.id, "prefer": e.id, "stage": "solo"})
    return q


def _word_queue(child, today, n=5):
    """5 новых слов: flashcard → picture choice → tiles (упрощённый цикл FR-EN-2)."""
    due_en = srs_svc.due_items(child, today).filter(item_type="word").count()
    if due_en > 25:
        return []
    learned_ids = set(
        child.review_items.filter(item_type="word").values_list("word_id", flat=True)
    )
    words = list(
        VocabularyWord.objects.filter(language="en", status="published")
        .exclude(id__in=learned_ids)
        .order_by("order", "id")[:n]
    )
    q = []
    for w in words:
        q.append({"t": "word", "id": w.id, "mode": "flashcard"})
        q.append({"t": "word", "id": w.id, "mode": "picture_choice"})
        q.append({"t": "word", "id": w.id, "mode": "tiles"})
    return q, words


def _review_queue(child, today, limit, budget_s):
    due = srs_svc.due_items(child, today).exclude(skill__status="archived").exclude(exercise__status="archived")
    items = list(due[:limit])
    items = interleave(items, key=lambda it: it.group_key())
    q = []
    used = 0
    for it in items:
        est = 30
        if used + est > budget_s:
            break
        q.append({"t": "review", "item": it.id})
        used += est
    return q, used


@transaction.atomic
def ensure_mission(child, today: dt.date | None = None) -> DailyMission:
    today = today or timezone.localdate()
    mission, created = DailyMission.objects.get_or_create(child=child, date=today)
    if not created and mission.blocks.exists():
        return mission

    # Дни без миссии
    if today.weekday() in (child.settings.days_off or []):
        Block.objects.create(
            child=child, mission=mission, order=0, kind="surprise",
            title="Сегодня выходной 🎁", queue=[], status="done", est_seconds=0,
        )
        mission.status = "done"
        mission.completed_at = timezone.now()
        mission.save()
        return mission

    # Диагностика (принятое улучшение №1)
    diag = DiagnosticResult.objects.filter(child=child).first()
    order = 0
    if diag is None or not diag.completed_at:
        q = _build_diagnostic(child)
        Block.objects.create(
            child=child, mission=mission, order=order, kind="diagnostic",
            title="Давай познакомимся", subject_code="math", queue=q,
            est_seconds=20 * 60, meta={"level": 1},
        )
        order += 1
        mission.planned_seconds = 20 * 60
        mission.save()
        return mission

    mission.status = "pending"
    return build_regular(child, mission, today, order)


def build_regular(child, mission: DailyMission, today: dt.date, order: int = 0) -> DailyMission:
    """Обычная миссия: разминка → повторение → урок → 5 слов → сюрприз (FR-MIS-1)."""
    # 1. Разминка
    warm_skill = None
    mastered = SkillMastery.objects.filter(child=child, status="mastered", skill__status="published").select_related("skill").first()
    if mastered:
        warm_skill = mastered.skill
    else:
        warm_skill = current_skill(child, "math")
    if warm_skill:
        ex = Exercise.objects.filter(skill=warm_skill, status="published", difficulty=1).order_by("?").first()
        queue = [{"t": "ex", "id": ex.id, "stage": "warmup"}] if ex else []
        Block.objects.create(
            child=child, mission=mission, order=order, kind="warmup", title="Разминка",
            subject_code=warm_skill.topic.unit.subject.code, skill=warm_skill, queue=queue, est_seconds=60,
            meta={"level": 1},
        )
        order += 1

    # 2. Повторение ≤ 40% ≈ 360 с, ≤ 15 карточек
    rev_q, rev_s = _review_queue(child, today, child.settings.srs_daily_limit, int(TARGET * 0.4))
    if rev_q:
        Block.objects.create(
            child=child, mission=mission, order=order, kind="review",
            title=f"Повторим {len(rev_q)}", queue=rev_q, est_seconds=rev_s or 180,
            meta={"level": 1},
        )
        order += 1

    # 3. Назначенный родителем навык
    assigned = AssignedSkill.objects.filter(child=child, date=today, used=False, skill__status="published").select_related("skill").first()
    lesson_skill = assigned.skill if assigned else None
    if lesson_skill is not None:
        from apps.learning.known import is_known
        if is_known(child, lesson_skill):
            assigned.used = True
            assigned.save(update_fields=["used"])
            assigned = None
            lesson_skill = None
    # приоритет предметов по дню недели (D-204, D-805, D-900): Пн/Пт — math, Вт/Чт — русский,
    # Ср/Сб — белорусский, Вс — «Человек и мир»; en — урок слов отдельно. Нет контента — математика.
    if lesson_skill is None:
        primary = {1: "ru", 3: "ru", 2: "by", 5: "by", 6: "cim"}.get(today.weekday(), "math")
        lesson_skill = current_skill(child, primary) or current_skill(child, "math")
    if lesson_skill:
        Block.objects.create(
            child=child, mission=mission, order=order, kind="lesson",
            title=lesson_skill.title, subject_code=lesson_skill.topic.unit.subject.code, skill=lesson_skill,
            queue=_lesson_queue(lesson_skill), est_seconds=5 * 60, meta={"level": 1},
        )
        order += 1
        if assigned:
            assigned.used = True
            assigned.save(update_fields=["used"])

    # 4. Английские слова
    wq, words = _word_queue(child, today, 5)
    if wq:
        Block.objects.create(
            child=child, mission=mission, order=order, kind="words",
            title="5 слов (EN)", subject_code="en", queue=wq,
            est_seconds=3 * 60, meta={"level": 1, "word_ids": [w.id for w in words]},
        )
        order += 1

    # 5. Сюрприз
    Block.objects.create(
        child=child, mission=mission, order=order, kind="surprise",
        title="Сюрприз 🎁", queue=[{"t": "celebrate"}], est_seconds=30, meta={},
    )
    mission.planned_seconds = TARGET
    mission.save()
    return mission




def _build_diagnostic(child):
    """~20 мин: по 2–3 задания с первых навыков math + несколько слов EN."""
    q = []
    for code in ("math",):
        skills = _skills_for(child, code)[:4]
        for sk in skills:
            for e in Exercise.objects.filter(skill=sk, status="published", difficulty=1).order_by("id")[:2]:
                q.append({"t": "ex", "id": e.id, "stage": "diag", "skill": sk.id})
    words = VocabularyWord.objects.filter(language="en", status="published").order_by("order")[:5]
    for w in words:
        q.append({"t": "word", "id": w.id, "mode": "picture_choice"})
    return q


def advance_block(block: Block):
    block.position += 1
    if block.position >= len(block.queue):
        block.status = "done"
        block.completed_at = timezone.now()
        if block.kind == "lesson" and block.skill_id:
            m, _ = SkillMastery.objects.get_or_create(child=block.child, skill=block.skill)
            m.lessons_done += 1
            m.save(update_fields=["lessons_done"])
            from apps.rewards import stars as stars_svc

            stars_svc.award(block.child, 5, "lesson", block.pk, today=timezone.localdate())
    else:
        block.status = "in_progress"
    block.save()


@transaction.atomic
def complete_mission_if_done(mission: DailyMission, today: dt.date):
    if mission.status == "done":
        return []
    blocks = list(mission.blocks.all())
    if not blocks or any(b.status != "done" for b in blocks if b.kind != "surprise"):
        # сюрприз закрываем когда всё остальное done
        others = [b for b in blocks if b.kind != "surprise"]
        if others and all(b.status == "done" for b in others):
            for b in blocks:
                if b.kind == "surprise" and b.status != "done":
                    b.status = "done"
                    b.completed_at = timezone.now()
                    b.save()
        else:
            return []
    if any(b.status != "done" for b in mission.blocks.all()):
        return []
    mission.status = "done"
    mission.completed_at = timezone.now()
    mission.save()
    from apps.rewards import streaks, badges
    from apps.rewards import stars as stars_svc

    stars_svc.award(mission.child, 10, "mission", f"{mission.pk}", today=today)
    st, comeback = streaks.on_mission_done(mission.child, today)
    return badges.evaluate(mission.child, "mission_done", comeback=comeback)


@transaction.atomic
def finish_diagnostic(block: Block, today: dt.date):
    """Диагностика пройдена → результат сохранён, в ту же миссию добавляется обычная миссия дня."""
    DiagnosticResult.objects.update_or_create(child=block.child, defaults={"completed_at": timezone.now()})
    mission = block.mission
    if mission is None or mission.blocks.exclude(kind="diagnostic").exists():
        return
    order = (mission.blocks.order_by("-order").values_list("order", flat=True).first() or 0) + 1
    build_regular(block.child, mission, today, order)
    mission.status = "in_progress"
    mission.save(update_fields=["status"])
