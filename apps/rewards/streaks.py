"""Серии дней (GAM-8…GAM-11) и недельный ритм «5 из 7»."""
from __future__ import annotations

import datetime as dt

from apps.missions.models import DailyMission

from .models import Streak

WEEK_WINDOW = 7
WEEK_GOOD = 5  # «хорошая неделя»: столько учебных дней из семи достаточно


def get(child) -> Streak:
    obj, _ = Streak.objects.get_or_create(child=child)
    return obj


def week_progress(child, today: dt.date) -> tuple[int, int]:
    """Сколько дней с выполненной миссией за последние 7 календарных дней (включая сегодня)."""
    start = today - dt.timedelta(days=WEEK_WINDOW - 1)
    n = (
        DailyMission.objects.filter(child=child, status="done", date__gte=start, date__lte=today)
        .values("date")
        .distinct()
        .count()
    )
    return n, WEEK_WINDOW


def on_mission_done(child, today: dt.date) -> tuple[Streak, bool]:
    """Вернуть (streak, comeback). comeback — серия началась заново после перерыва; это не «проигрыш»."""
    s = get(child)
    # начисление заморозки в понедельник
    week = today.isocalendar()[1]
    if s.freezes_week != week and today.weekday() == 0:
        s.freezes_available = min(2, s.freezes_available + 1)
        s.freezes_week = week

    comeback = False
    if s.last_counted_date == today:
        s.save()
        return s, False
    if s.last_counted_date:
        gap = (today - s.last_counted_date).days
        # дни off не прерывают — упрощённо: считаем календарные; parent days_off вычитаем
        off = set(child.settings.days_off or [])
        real_gap = sum(1 for i in range(1, gap) if (s.last_counted_date + dt.timedelta(days=i)).weekday() not in off)
        if real_gap == 0:
            s.current += 1
        elif real_gap == 1 and s.freezes_available > 0:
            s.freezes_available -= 1
            s.current += 1
        else:
            # Любой разрыв — «С возвращением!», а не «серия сгорела».
            comeback = True
            s.current = 1
            s.welcome_date = today
    else:
        s.current = 1
    s.best = max(s.best, s.current)
    s.last_counted_date = today
    s.save()
    return s, comeback
