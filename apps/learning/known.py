"""Знакомые темы: ребёнок отмечает то, что уже знает, и не занимается этим.

Простая отметка, без теста и без звёзд. Тема считается пройденной для
разблокировки следующих, но не «освоенной» за занятия.
"""
from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.content.models import Skill, Topic

from .models import Block, KnownTopic


def known_skill_ids(child) -> set[int]:
    return set(KnownTopic.objects.filter(child=child).values_list("skill_id", flat=True))


def known_topic_ids(child, skill_ids: set[int] | None = None) -> set[int]:
    """id разделов (content.Topic), в которых все опубликованные навыки отмечены как знакомые."""
    ids = skill_ids if skill_ids is not None else known_skill_ids(child)
    if not ids:
        return set()
    topics = Topic.objects.filter(skills__id__in=ids, skills__status="published").distinct()
    result = set()
    for topic in topics:
        published = set(topic.skills.filter(status="published").values_list("id", flat=True))
        if published and published <= ids:
            result.add(topic.id)
    return result


def is_known(child, skill) -> bool:
    skill_id = skill if isinstance(skill, int) else skill.id
    return KnownTopic.objects.filter(child=child, skill_id=skill_id).exists()


def effective_status(mastery_status: str | None, known: bool) -> str:
    if known:
        return "known"
    return mastery_status or "not_started"


def prereq_status(mastery, known: bool) -> str:
    """Статус для проверки разблокировки: знакомая тема открывает следующие."""
    if known:
        return "known"
    return mastery.status if mastery else "not_started"


def skills_in_subject(subject_code: str):
    return list(
        Skill.objects.filter(topic__unit__subject__code=subject_code, status="published")
        .select_related("topic__unit__subject")
        .order_by("topic__unit__order", "topic__order", "order", "id")
    )


def skills_until(skill) -> list:
    """Все опубликованные навыки того же предмета до этого включительно (порядок программы)."""
    skills = skills_in_subject(skill.topic.unit.subject.code)
    found = []
    for sk in skills:
        found.append(sk)
        if sk.id == skill.id:
            return found
    return []


def _close_open_lessons(child, skill_ids: set[int]) -> None:
    """Закрыть незавершённые уроки по этим темам без начисления звёзд."""
    if not skill_ids:
        return
    now = timezone.now()
    blocks = Block.objects.filter(
        child=child,
        skill_id__in=skill_ids,
        status__in=("pending", "in_progress"),
        kind__in=("lesson", "free"),
    )
    for block in blocks:
        meta = dict(block.meta or {})
        meta["skipped_as_known"] = True
        block.meta = meta
        block.status = "done"
        block.completed_at = now
        block.save(update_fields=["meta", "status", "completed_at"])


def refresh_pending_missions(child) -> None:
    """Пересобрать ещё не начатые миссии, чтобы урок не предлагал уже знакомую тему."""
    from apps.missions.builder import build_regular
    from apps.missions.models import DailyMission

    for mission in DailyMission.objects.filter(child=child, status="pending"):
        blocks = list(mission.blocks.all())
        if not blocks:
            continue
        if any(b.kind == "diagnostic" for b in blocks):
            continue
        if any(b.status != "pending" for b in blocks):
            continue
        mission.blocks.all().delete()
        build_regular(child, mission, mission.date, 0)


@transaction.atomic
def mark_known(child, skills, *, source="manual") -> int:
    """Отметить навыки как знакомые. Звёзды не начисляются. Возвращает, сколько новых отметок."""
    if not isinstance(skills, (list, tuple, set)):
        skills = [skills]
    skill_objs = []
    for s in skills:
        skill_objs.append(s if isinstance(s, Skill) else Skill.objects.get(pk=s))
    skill_objs = [s for s in skill_objs if s.status == "published"]
    if not skill_objs:
        return 0
    existing = known_skill_ids(child)
    created = 0
    for skill in skill_objs:
        if skill.id in existing:
            continue
        KnownTopic.objects.get_or_create(child=child, skill=skill, defaults={"source": source})
        created += 1
    ids = {s.id for s in skill_objs}
    _close_open_lessons(child, ids)
    if created:
        refresh_pending_missions(child)
    return created


@transaction.atomic
def unmark_known(child, skills) -> int:
    if not isinstance(skills, (list, tuple, set)):
        skills = [skills]
    ids = [s if isinstance(s, int) else s.id for s in skills]
    deleted, _ = KnownTopic.objects.filter(child=child, skill_id__in=ids).delete()
    return deleted


@transaction.atomic
def mark_until(child, skill, *, source="manual") -> int:
    return mark_known(child, skills_until(skill), source=source)


@transaction.atomic
def set_known_for_child(child, skill_ids, *, source="sync") -> dict:
    """Заменить набор знакомых тем ребёнка (только опубликованные навыки)."""
    wanted = set()
    if skill_ids:
        wanted = set(
            Skill.objects.filter(pk__in=list(skill_ids), status="published").values_list("id", flat=True)
        )
    current = known_skill_ids(child)
    to_add = wanted - current
    to_remove = current - wanted
    if to_add:
        mark_known(child, list(to_add), source=source)
    if to_remove:
        unmark_known(child, list(to_remove))
        refresh_pending_missions(child)
    return {"added": len(to_add), "removed": len(to_remove), "skill_ids": sorted(wanted)}


def expand_topic_ids(topic_ids) -> set[int]:
    """id навыков всех опубликованных тем из списка content.Topic."""
    if not topic_ids:
        return set()
    return set(
        Skill.objects.filter(topic_id__in=list(topic_ids), status="published").values_list("id", flat=True)
    )


def payload_for(child) -> dict:
    """Набор знакомых тем для офлайн-библиотеки и синхронизации."""
    sids = known_skill_ids(child)
    tids = known_topic_ids(child, sids)
    return {
        "skill_ids": sorted(sids),
        "topic_ids": sorted(tids),
    }
