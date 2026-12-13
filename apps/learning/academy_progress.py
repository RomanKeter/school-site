"""Pure pilot-v1 projection. No writes to the prior course, SRS or rewards."""
from collections import Counter, defaultdict, deque
from datetime import timedelta
from zoneinfo import ZoneInfo

from apps.accounts.utils import local_now
from .models import AcademyEvent, DailyActivity


def pause_reason(child, now=None):
    now = now or local_now(child.family)
    settings = child.settings
    start, end = settings.quiet_from, settings.quiet_to
    clock = now.time()
    if (start <= clock < end) if start <= end else (clock >= start or clock < end):
        return "quiet"
    seconds = DailyActivity.objects.filter(child=child, date=now.date()).values_list(
        "active_seconds", flat=True
    ).first() or 0
    return "limit" if seconds >= settings.limit_for(now.date()) * 60 else ""


def fingerprint(position, data):
    # Printed addresses and equivalent template variants must not manufacture evidence.
    return data.get("equivalence_id") or data.get("expression") or position.address


def meets(window, first_day):
    if len(window) != 5 or len({entry[1] for entry in window}) < 2:
        return False
    first = [x for x in window if x[2] == "independent"]
    return (len(first) >= 4 and any(x[3] == "transfer" for x in first)
            and any(x[3] == "delayed" and x[1] > first_day for x in first))


def summarize(events):
    """Chronological tuples (identity, local date, category, server-assigned purpose)."""
    counts = Counter()
    seen, helped, revealed, errors = set(), set(), set(), set()
    window = deque(maxlen=5)
    first_day = next_review = None
    mastered = False
    interval = 0
    difficulties = set()
    for key, day, category, purpose in events:
        if category in ("hint1", "hint2", "solution"):
            if category == "solution":
                counts["solution_views"] += 1
                revealed.add(key)
            else:
                counts["hint_views"] += 1
                helped.add(key)
            continue
        if category == "incorrect":
            errors.add(key)
            difficulties.add(key)
            counts["incorrect"] += 1
            next_review = day + timedelta(days=1)
            interval = 0
            continue
        if category not in ("independent", "corrected", "assisted", "after_solution", "repeat"):
            continue
        if key in seen or category == "repeat":
            counts["repeat"] += 1
            continue
        seen.add(key)
        if key in revealed:
            category = "after_solution"
        elif key in helped and category != "after_solution":
            category = "assisted"
        elif key in errors and category == "independent":
            category = "corrected"
        counts[category] += 1
        if category not in ("independent", "corrected"):
            continue
        first_day = first_day or day
        window.append((key, day, category, purpose))
        if meets(window, first_day):
            mastered = True
            if category == "independent":
                difficulties.clear()
        if next_review is None or (
            purpose == "delayed" and day >= next_review and category == "independent"
        ):
            next_review = day + timedelta(days=(1, 3, 7, 14)[interval])
            interval = min(3, interval + 1)

    state = "изучаю" if not window else "закрепляю"
    if mastered:
        state = "пора освежить" if len(difficulties) >= 2 else "освоено"
    advice = "Данных пока недостаточно. Попробуйте один новый пример."
    if difficulties:
        advice = "Были затруднения. Предложите ещё один пример с моделью долей."
    elif mastered:
        advice = "Можно вернуться к навыку позже для короткого повторения."
    elif window:
        advice = "Попробуйте новый пример в другом контексте."
    return {
        "policy": "pilot-v1", "state": state, "mastered_before": mastered,
        "distinct_window": len(window), "next_optional_review": next_review,
        "counts": {key: counts[key] for key in (
            "independent", "corrected", "assisted", "after_solution", "solution_views",
            "hint_views", "repeat", "incorrect",
        )},
        "recommendation": advice,
    }


def report(child):
    zone = ZoneInfo(child.family.timezone)
    groups = defaultdict(list)
    events = (AcademyEvent.objects.filter(child=child, policy="pilot-v1")
              .exclude(category="").select_related("revision__position").order_by("created_at", "pk"))
    for event in events.iterator():
        rev = event.revision
        pos = rev.position
        groups[pos.skill_code].append((
            fingerprint(pos, rev.data), event.created_at.astimezone(zone).date(),
            event.category, rev.data.get("purpose", "practice"),
        ))
    return {skill: summarize(history) for skill, history in groups.items()}
