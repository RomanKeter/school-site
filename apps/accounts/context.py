from .utils import get_child, local_today


def child_context(request):
    child = get_child(request) if hasattr(request, "user") else None
    if not child:
        return {}
    from apps.rewards.models import Streak
    from apps.rewards.prize import for_child as family_prize
    from apps.rewards.stars import balance
    from apps.rewards.streaks import week_progress

    streak = Streak.objects.filter(child=child).first()
    today = local_today(child.family)
    week_done, week_goal = week_progress(child, today)
    try:
        from apps.messaging.services import unread_count
        unread = unread_count(child)
    except Exception:  # таблицы сообщений ещё нет (до миграции)
        unread = 0
    return {
        "current_child": child,
        "star_balance": balance(child),
        "streak_current": streak.current if streak else 0,
        "streak_freezes": streak.freezes_available if streak else 0,
        "week_done": week_done,
        "week_goal": week_goal,
        "week_good": week_done >= 5,
        "family_prize": family_prize(child),
        "unread_messages": unread,
        "welcome_back": bool(streak and streak.welcome_date == today),
    }
