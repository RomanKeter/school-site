"""Семейный приз: родитель назначает награду за N звёзд, ребёнок видит прогресс."""
from __future__ import annotations

from .stars import balance


def for_child(child) -> dict | None:
    """None, если приз не задан. Иначе title, need, have, done."""
    try:
        s = child.settings
    except Exception:
        return None
    title = (s.prize_title or "").strip()
    need = s.prize_stars
    if not title or not need or need < 1:
        return None
    have = balance(child)
    return {"title": title, "need": need, "have": have, "done": have >= need}
