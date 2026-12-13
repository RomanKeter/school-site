"""«Почему так?»: детское объяснение после неверного ответа.

Источник по порядку: payload.explain → solution_steps → последняя подсказка → просто верный ответ.
"""
from __future__ import annotations

from .hints import hint_ladder


def chosen_text(exercise, given) -> str:
    """Что ответил ребёнок, коротко и по-человечески (или пустая строка)."""
    if not isinstance(given, dict) or exercise is None:
        return ""
    payload = exercise.payload or {}
    if given.get("id") not in (None, ""):
        for o in payload.get("options") or []:
            if isinstance(o, dict) and o.get("id") == given["id"]:
                return str(o.get("text") or "")
        return ""
    v = given.get("value")
    if isinstance(v, (str, int, float)) and str(v).strip():
        return str(v).strip()
    return ""


def build_why(exercise, fb: dict, given) -> dict:
    payload = (exercise.payload or {}) if exercise else {}
    steps = list(fb.get("solution_steps") or [])
    explain = (payload.get("explain") or "").strip()
    hint = ""
    if not explain and not steps and exercise is not None:
        ladder = hint_ladder(exercise)
        if ladder:
            hint = ladder[-1]
    return {
        "chosen": chosen_text(exercise, given),
        "distractor": fb.get("distractor") or "",
        "correct_answer": fb.get("correct_answer") or "",
        "explain": explain,
        "steps": steps,
        "hint": hint,
    }
