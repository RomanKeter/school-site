"""Лестница подсказок: только по кнопке, по одной, первый уровень не выдаёт ответ."""
from __future__ import annotations

import re

from apps.ai.safety import _norm_answer, answer_strings

# Если авторская подсказка 1-го уровня уже содержит ответ, показываем эту опору.
SAFE_L1 = {
    "en": "Посмотри, кто стоит в начале предложения, про какое время речь: сейчас или уже прошло. Правило этой темы подскажет форму.",
    "ru": "Вспомни правило этой темы. Найди в предложении то слово, к которому оно применяется.",
    "by": "Узгадай правіла гэтай тэмы. Паглядзі, да якога слова яно падыходзіць.",
    "math": "Ещё раз прочитай условие и сделай первый шаг по правилу этой темы — не перескакивай сразу к ответу.",
    "cim": "Вспомни, что мы разбирали в этой теме, затем отбрось варианты, которые точно не подходят.",
}
SAFE_L2 = {
    "en": "Найди в условии слова-маячки времени, подлежащее. От них зависит форма.",
    "ru": "Найди в условии то место, где применяется правило, и проверь его ещё раз.",
    "by": "Знайдзі ў умове месца, дзе працуе правіла, і правер яго яшчэ раз.",
    "math": "Выпиши данные из условия и сделай следующий шаг правила, затем проверь вычисление.",
    "cim": "Сравни каждый вариант с тем, что ты уже знаешь по этой теме.",
}
NO_MORE = "Больше подсказок нет. Попробуй сам — или после третьей попытки можно посмотреть, как решать."


def _strip_markup(text: str) -> str:
    t = re.sub(r"\+\+([^+]+)\+\+", r"\1", text or "")
    t = re.sub(r"==([^=]+)==", r"\1", t)
    t = re.sub(r"!!([^!]+)!!", r"\1", t)
    t = t.replace("**", "")
    return t


def hint_reveals_answer(text: str, exercise) -> bool:
    """Строже, чем ИИ-фильтр: в подсказке не должно быть самого ответа (was, 16/5 и т.п.).

    Для английского пропуска ИИ-фильтр разрешает назвать слово, но не целое предложение (D-110).
    На кнопке «Подсказка» первый уровень так делать нельзя: ребёнок ещё не отвечал, а варианты рядом.
    """
    t = _norm_answer(_strip_markup(text))
    raw = _norm_answer(text or "")
    for a in answer_strings(exercise):
        if not a:
            continue
        # Одна буква («и», «і») часто бывает союзом. Утечка — только если буква выделена как ответ.
        if len(a) == 1 and a.isalpha():
            marked = r"(?:\+\+|==|!!|«|\"|'|буква\s)" + re.escape(a) + r"(?:\+\+|==|!!|»|\"|')"
            if re.search(marked, raw):
                return True
            continue
        if re.search(r"(?<![\w/.,])" + re.escape(a) + r"(?![\w/]|[.,]\d)", t):
            return True
    return False


def _subject(exercise) -> str:
    try:
        return exercise.skill.topic.unit.subject.code
    except Exception:
        return ""


def _author_hints(exercise) -> list[str]:
    raw = (exercise.payload or {}).get("hints") or []
    out, seen = [], set()
    for h in sorted(raw, key=lambda x: int((x or {}).get("level") or 0) if isinstance(x, dict) else 0):
        if not isinstance(h, dict):
            continue
        text = (h.get("text") or "").strip()
        if not text:
            continue
        key = _norm_answer(_strip_markup(text))
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def hint_ladder(exercise) -> list[str]:
    """До трёх разных текстов: 1-й без ответа, без повторов."""
    subj = _subject(exercise)
    authors = _author_hints(exercise)
    safe = [t for t in authors if not hint_reveals_answer(t, exercise)]
    leaking = [t for t in authors if hint_reveals_answer(t, exercise)]
    ladder: list[str] = []

    def add(text: str):
        if not text:
            return
        key = _norm_answer(_strip_markup(text))
        if not key or any(_norm_answer(_strip_markup(x)) == key for x in ladder):
            return
        ladder.append(text)

    if safe:
        add(safe[0])
    else:
        add(SAFE_L1.get(subj) or SAFE_L1["ru"])
    if len(safe) >= 2:
        add(safe[1])
    else:
        add(SAFE_L2.get(subj) or SAFE_L2["ru"])
    # Последний уровень: следующая авторская (даже с ответом) — только если ребёнок сам дошёл до 3-й.
    rest = (safe[2:] if len(safe) >= 3 else []) + leaking
    if rest:
        add(rest[0])
    return ladder[:3]


def hint_for_level(exercise, level: int) -> tuple[str, int, int, bool]:
    """Текст, фактический уровень, всего, это последняя?"""
    ladder = hint_ladder(exercise)
    total = max(1, len(ladder))
    level = max(1, int(level or 1))
    if level > total:
        return NO_MORE, total, total, True
    return ladder[level - 1], level, total, level >= total



# ---------- Третья, развёрнутая подсказка (ТЗ) ----------
# Открывается изнутри второй подсказки, не нумеруется и стоит звёздочку (см. services.submit_answer).
# Опирается на уже решённые ребёнком похожие задания, а если их нет — на ступеньки ниже (до 4).
EXPANDED_COST = 1
LADDER_DEPTH = 4


def similar_solved(child, exercise, limit: int = 3):
    """Похожие задания, которые ребёнок уже решил сам верно: та же тема, последние сначала."""
    from .models import Attempt

    if child is None or exercise is None or not exercise.skill_id:
        return []
    out, seen = [], set()
    qs = (Attempt.objects.filter(child=child, is_final=True, is_correct=True, exercise__skill_id=exercise.skill_id)
          .exclude(exercise_id=exercise.id).select_related("exercise").order_by("-created_at")[:40])
    for a in qs:
        if a.exercise_id in seen:
            continue
        seen.add(a.exercise_id)
        out.append(a)
        if len(out) >= limit:
            break
    return out


def ladder_down(skill, depth: int = LADDER_DEPTH):
    """Ступеньки обучения ниже текущей темы (предшествующие темы), не больше depth ступенек."""
    if skill is None:
        return []
    steps, seen, frontier = [], {skill.id}, [skill]
    for _ in range(depth):
        nxt = []
        for s in frontier:
            for p in s.prerequisites.filter(status="published"):
                if p.id not in seen:
                    seen.add(p.id)
                    nxt.append(p)
        if not nxt:
            break
        steps.append(nxt[0])
        frontier = nxt[:1]
    return steps


def expanded_hint(child, exercise) -> dict:
    ladder = hint_ladder(exercise)
    text = ladder[2] if len(ladder) >= 3 else ""
    solved = similar_solved(child, exercise)
    steps = [] if solved else ladder_down(getattr(exercise, "skill", None))
    skill = getattr(exercise, "skill", None)
    return {"text": text, "solved": solved, "steps": steps, "skill": skill, "cost": EXPANDED_COST}
