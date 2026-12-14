from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.utils import child_required, local_now, local_today
from apps.learning import services as learn_svc
from apps.learning.models import Block

from . import builder
from .models import DailyMission


SUBJECT_GEN = {"math": "математики", "ru": "русского языка", "en": "английского", "by": "белорусского языка", "cim": "«Человек и мир»"}


def fenya_mission_line(blocks):
    """Феня называет сегодняшние шаги — только из реальных блоков миссии (не диагностика)."""
    if not blocks or any(b.kind == "diagnostic" for b in blocks):
        return ""
    parts = []
    for b in blocks:
        if b.kind == "warmup":
            parts.append("разминка")
        elif b.kind == "review":
            parts.append("повторение")
        elif b.kind == "lesson":
            subj = SUBJECT_GEN.get(b.subject_code)
            parts.append(f"урок {subj}" if subj else "урок")
        elif b.kind == "words":
            parts.append("5 английских слов")
    if not parts:
        return ""
    return "Миссия дня: " + ", ".join(parts) + ". Начинаем."


def fenya_home_line(mission, blocks):
    """Приветствие директора Фени на главной ребёнка — при любом состоянии миссии.

    Раньше Феня был только у «чистой» миссии в статусе pending; в день знакомства
    (диагностика) и во время/после миссии его не было видно совсем.
    """
    if mission.status == "done":
        return "Миссия дня выполнена. Сегодня достаточно. Хочешь ещё — открой свободную практику."
    if any(b.kind == "diagnostic" for b in blocks):
        return "Я директор этой школы. Сначала Мася познакомится с тобой: несколько задач без оценок. Потом я составлю тебе миссию дня."
    if mission.status == "pending":
        return fenya_mission_line(blocks) or "Миссия дня готова. Начинаем."
    return "Миссия уже идёт. Продолжаем с того места, где остановились."


@child_required
def home(request):
    child = request.child
    today = local_today(child.family)
    now = local_now(child.family)
    if learn_svc.is_quiet_hours(child, now):
        return render(request, "child/quiet.html", {"until": child.settings.quiet_to})
    if learn_svc.limit_reached(child, today):
        return render(request, "child/limit.html")
    act = learn_svc.activity_get(child, today)
    if act.break_started_at and (now - act.break_started_at).total_seconds() < 60:
        left = 60 - int((now - act.break_started_at).total_seconds())
        return render(request, "child/break.html", {"left": left})
    mission = builder.ensure_mission(child, today)
    blocks = list(mission.blocks.all())
    current = next((b for b in blocks if b.status != "done"), None)
    done_s = sum(b.est_seconds for b in blocks if b.status == "done")
    total_s = sum(b.est_seconds for b in blocks) or 1
    hour = now.hour
    hello = "Доброе утро!" if hour < 12 else ("Добрый день!" if hour < 18 else "Добрый вечер!")
    n = len(blocks)
    word = "шаг" if n % 10 == 1 and n % 100 != 11 else ("шага" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "шагов")
    greeting = f"{hello} Сегодня {n} {word}"
    from apps.rewards.models import Streak
    st = Streak.objects.filter(child=child).first()
    if st and st.welcome_date == today:
        greeting = "С возвращением! Рада снова тебя видеть."
    return render(request, "child/home.html", {
        "greeting": greeting,
        "fenya_say": fenya_home_line(mission, blocks),
        "mission": mission,
        "blocks": blocks,
        "current": current,
        "progress_pct": int(100 * done_s / total_s),
        "left_min": max(0, (total_s - done_s) // 60),
        "repeat": _repeat_suggestion(child, today),
    })


def _repeat_suggestion(child, today):
    try:
        from apps.cabinet.rating import suggestion
        return suggestion(child, today)
    except Exception:  # подсказка на главной не должна ломать главную
        return None


@child_required
@require_POST
def start_mission(request):
    child = request.child
    today = local_today(child.family)
    mission = builder.ensure_mission(child, today)
    if mission.status == "pending":
        mission.status = "in_progress"
        mission.save(update_fields=["status"])
    block = mission.blocks.exclude(status="done").order_by("order").first()
    if not block:
        return redirect("home")
    return redirect("play_block", block_id=block.id)


@child_required
@require_POST
def practice_skill(request, skill_id):
    """Тап по острову → урок/практика навыка (вне миссии, в пределах дневного лимита)."""
    from apps.content.models import Skill
    from apps.learning.known import known_skill_ids, prereq_status
    from apps.learning.mastery import is_unlocked
    from apps.learning.models import SkillMastery

    child = request.child
    skill = get_object_or_404(Skill, pk=skill_id, status="published")
    pr = list(skill.prerequisites.all())
    known = known_skill_ids(child)
    sts = {m.skill_id: m for m in SkillMastery.objects.filter(child=child, skill__in=pr)}
    if pr and not is_unlocked([prereq_status(sts.get(p.id), p.id in known) for p in pr]):
        return redirect("map", subject_code=skill.topic.unit.subject.code)
    block = Block.objects.create(
        child=child, kind="lesson", title=skill.title, skill=skill,
        subject_code=skill.topic.unit.subject.code, queue=builder._lesson_queue(skill), meta={"level": 1},
    )
    return redirect("play_block", block_id=block.id)


def textbook_map_response(request, subject_code):
    """Карта математики по оглавлению учебника (если курс учебника импортирован), иначе None."""
    from apps.content.models import Skill
    from apps.learning.mastery import STATUS_VIEW
    from apps.learning.models import SkillMastery

    if subject_code == "math":
        from apps.content.math_textbook import catalog, find_lesson
        from apps.content.textbook_course import PREFIX

        book = catalog()
        active = Skill.objects.filter(topic__external_key__startswith=PREFIX, status="published")
        if book and active.exists():
            current_key = request.session.get("math_textbook_lesson")
            task = request.session.get("math_textbook_task", [])
            progress = {}
            rows = SkillMastery.objects.filter(child=request.child, skill__in=active).values_list(
                "skill__topic__external_key", "status", "lessons_done",
            )
            for topic_key, status, done in rows:
                progress[topic_key.removeprefix(PREFIX)] = (
                    STATUS_VIEW[status][1] if status != "not_started" else "Урок пройден" if done else ""
                )
            chapters = [
                {**chapter, "lessons": [
                    {**lesson, "status": progress.get(lesson["key"], "")}
                    for lesson in book["lessons"] if lesson["chapter"] == chapter["number"]
                ], "open": chapter["number"] == 1 or any(
                    lesson["key"] == current_key and lesson["chapter"] == chapter["number"] for lesson in book["lessons"]
                )}
                for chapter in book["chapters"]
            ]
            number = request.GET.get("number", "").strip()
            part = request.GET.get("part", "1")
            matches = []
            if number.isascii() and number.isdigit() and len(number) <= 3 and part in ("1", "2"):
                matches = [
                    {"lesson": lesson, "task": exercise}
                    for lesson in book["lessons"] if lesson["part"] == int(part)
                    for exercise in lesson["exercises"] if exercise["number"] == int(number)
                ]
            return render(request, "child/textbook_map.html", {
                "chapters": chapters, "matches": matches, "number": number, "part": part, "resume_lesson": find_lesson(current_key),
                "resume_task": task[1] if len(task) == 2 and task[0] == current_key else None,
            })
    return None


def build_map_context(request, subject_code):
    """Список тем предмета: статусы, знакомые темы, страница и режим отметки."""
    from django.urls import reverse

    from apps.content.models import Skill, Subject
    from apps.learning.known import known_skill_ids, prereq_status
    from apps.learning.mastery import STATUS_VIEW, is_unlocked
    from apps.learning.models import SkillMastery
    from apps.learning.paging import current_island_index, page_for_index, paginate, requested_page

    child = request.child
    subject = Subject.objects.filter(code=subject_code).first()
    skills = list(
        Skill.objects.filter(topic__unit__subject__code=subject_code, status="published")
        .select_related("topic").prefetch_related("prerequisites").order_by("topic__unit__order", "topic__order", "order")
    )
    masteries = {m.skill_id: m for m in SkillMastery.objects.filter(child=child, skill__in=skills)}
    known = known_skill_ids(child)
    islands = []
    for sk in skills:
        m = masteries.get(sk.id)
        is_known_topic = sk.id in known
        st = "known" if is_known_topic else (m.status if m else "not_started")
        pr = list(sk.prerequisites.all())
        pr_st = [prereq_status(masteries.get(p.id), p.id in known) for p in pr]
        locked = (not is_unlocked(pr_st) if pr else False) and not is_known_topic
        icon, label = STATUS_VIEW.get(st, ("🏝️", ""))
        islands.append({
            "skill": sk, "status": st, "icon": "🔒" if locked else icon,
            "label": "Сначала пройди: " + ", ".join(p.title for p in pr) if locked else label,
            "locked": locked,
            "known": is_known_topic,
        })
    if islands:
        cur = current_island_index(islands)
        islands[cur]["current"] = True
        default_page = page_for_index(cur)
    else:
        default_page = 1
    paging = paginate(islands, requested_page(request, default_page))
    marking = request.GET.get("mark") == "1" or request.POST.get("mark") == "1"
    list_url = reverse("map", args=[subject_code]) if subject else request.path
    return {
        "subject": subject,
        "islands": paging["items"],
        "list_url": list_url,
        "marking": marking,
        "pager_extra": "mark=1" if marking else "",
        **{k: paging[k] for k in (
            "page", "pages", "has_prev", "has_next", "prev_page", "next_page", "show_pager",
        )},
    }


@child_required
def map_view(request, subject_code):
    from apps.learning.paging import is_htmx

    book_map = textbook_map_response(request, subject_code)
    if book_map is not None:
        return book_map
    ctx = build_map_context(request, subject_code)
    if ctx["subject"] is None:
        return redirect("home")
    if is_htmx(request):
        return render(request, "child/_islands.html", ctx)
    return render(request, "child/map.html", ctx)
