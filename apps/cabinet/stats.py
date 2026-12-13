"""Сводка для личного кабинета ребёнка (только чтение уже имеющихся данных)."""
from __future__ import annotations

import datetime as dt
from collections import Counter

from django.db.models import Sum

from apps.accounts.utils import local_today
from apps.content.models import Skill, Subject
from apps.learning.models import Attempt, Block, SkillMastery
from apps.missions.models import DailyMission
from apps.rewards.models import StarTransaction
from apps.rewards.stars import balance
from apps.rewards.streaks import get as get_streak

WEEKDAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def _block_score(block, finals):
    got = finals.get(block.id)
    if not got or not got[1]:
        return None
    return round(100 * got[0] / got[1])


def build(child) -> dict:
    today = local_today(child.family)
    streak = get_streak(child)

    # --- предметы: освоено / всего
    total = Counter(
        Skill.objects.filter(status="published").values_list("topic__unit__subject_id", flat=True)
    )
    mastered = Counter(
        SkillMastery.objects.filter(child=child, status="mastered").values_list("skill__topic__unit__subject_id", flat=True)
    )
    subjects = []
    for s in Subject.objects.order_by("order"):
        t = total.get(s.id, 0)
        if not t:
            continue
        m = mastered.get(s.id, 0)
        subjects.append({"title": s.title, "icon": s.icon, "code": s.code, "done": m, "total": t,
                         "pct": round(100 * m / t)})

    # --- последние уроки с оценкой
    blocks = list(
        Block.objects.filter(child=child, status="done", kind__in=("lesson", "free", "warmup", "review", "words"))
        .exclude(completed_at=None).order_by("-completed_at")[:6]
    )
    finals = {}
    for bid, ok in Attempt.objects.filter(child=child, block__in=blocks, is_final=True).values_list("block_id", "is_correct"):
        c, n = finals.get(bid, (0, 0))
        finals[bid] = (c + (1 if ok else 0), n + 1)
    recent = []
    for b in blocks:
        sc = _block_score(b, finals)
        stars = None if sc is None else (3 if sc >= 80 else 2 if sc >= 50 else 1)
        recent.append({"title": b.title, "date": b.completed_at, "score": sc, "stars": stars})

    # --- неделя: сколько заданий решено по дням
    start = today - dt.timedelta(days=6)
    from django.utils import timezone
    tz = timezone.get_current_timezone()
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(child.family.timezone)
    per_day = Counter()
    for created in Attempt.objects.filter(child=child, is_final=True, created_at__date__gte=start - dt.timedelta(days=1)).values_list("created_at", flat=True):
        d = created.astimezone(tz).date()
        if d >= start:
            per_day[d] += 1
    days = []
    peak = max(per_day.values(), default=0)
    for i in range(7):
        d = start + dt.timedelta(days=i)
        n = per_day.get(d, 0)
        days.append({"label": WEEKDAYS[d.weekday()], "n": n, "h": round(100 * n / peak) if peak else 0, "today": d == today})

    # --- что повторить: начатые, но не освоенные, с низким результатом
    weak = []
    from apps.learning.known import known_skill_ids
    known = known_skill_ids(child)
    qs = (SkillMastery.objects.filter(child=child, attempts_count__gt=0)
          .exclude(status__in=("mastered", "not_started")).exclude(skill_id__in=known)
          .select_related("skill__topic").order_by("mastery")[:5])
    for m in qs:
        weak.append({"title": m.skill.title, "topic": m.skill.topic.title, "pct": round(m.mastery * 100)})

    return {
        "stars": balance(child),
        "streak": streak.current, "best": streak.best,
        "missions_done": DailyMission.objects.filter(child=child, status="done").count(),
        "skills_mastered": sum(mastered.values()),
        "subjects": subjects, "recent": recent, "days": days, "week_total": sum(per_day.values()), "weak": weak,
    }
