"""Оценка по темам в звёздочках (как на маркетплейсах): ряды 5★…1★, развёртка с причинами.

Правила (ТЗ «Личный кабинет»):
* оценка темы ставится только когда решено не меньше MIN_EVIDENCE разных заданий темы —
  одно удачное (или неудачное) задание оценку не формирует;
* учитываются последние итоговые ответы по каждому заданию темы (не больше WINDOW);
* верно с первой попытки без подсказок — 1 балл, верно после подсказки/второй попытки — 0.6,
  верно после третьей (развёрнутой) подсказки — 0.4, неверно — 0.
Только чтение уже записанных попыток; ничего не меняет в базе.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from apps.learning.models import Attempt

MIN_EVIDENCE = 5
WINDOW = 12


def answer_weight(is_correct: bool, attempt_no: int, hints_used: int) -> float:
    if not is_correct:
        return 0.0
    if hints_used >= 3:
        return 0.4
    if attempt_no <= 1 and hints_used == 0:
        return 1.0
    return 0.6


def stars_for(score: float) -> int:
    if score >= 0.9:
        return 5
    if score >= 0.75:
        return 4
    if score >= 0.55:
        return 3
    if score >= 0.35:
        return 2
    return 1


@dataclass
class TopicRating:
    skill_id: int
    title: str
    subject: str
    solved: int  # сколько разных заданий учтено
    first_try: int
    with_help: int
    wrong: int
    hints: int
    fast_wrong: int
    score: float = 0.0
    stars: int = 0
    weak_exercises: list = field(default_factory=list)

    @property
    def need(self) -> int:
        return max(0, MIN_EVIDENCE - self.solved)

    @property
    def pct(self) -> int:
        return round(self.score * 100)


def _pick(options, seed: str) -> str:
    h = int(hashlib.sha1(seed.encode()).hexdigest(), 16)
    return options[h % len(options)]


GUESS_HINTS = ("Похоже, подсказки тебе так понравились, что их хватали, как конфеты из вазочки. Вкусно, но голова любит потрудиться сама!",
               "Кажется, подсказки стали твоими лучшими друзьями. Дружить хорошо, но иногда попробуй сначала без них — Мася верит, что получится.")
GUESS_FAST = ("Кажется, кто-то отвечал со скоростью гепарда 🐆 — быстрее, чем успевал прочитать условие. Гепарды быстрые, но в математике выигрывают черепахи, которые читают внимательно.",
              "Некоторые ответы прилетели так быстро, будто их отправила ракета 🚀. Ракета — круто, но условие задачи стоит прочитать до старта.")
GUESS_WRONG = ("Возможно, правило этой темы ещё не до конца подружилось с тобой. Так бывает: правила стеснительные, к ним надо привыкнуть.",
               "Может быть, в тот день мозг хотел мультики, а не задачи 📺. Ничего — завтра он будет в настроении.")
GUESS_MIXED = ("Похоже, ты почти всё понимаешь, но мелкие ошибки-вредины прокрадываются в ответ. Ловим их внимательной проверкой!",)
SUPPORT = ("Ты справишься — Мася в тебя верит! 🐾 Ещё немного тренировки, и эта тема сдастся.",
           "Директор Феня говорит: «Ошибки — это ступеньки. По ним поднимаются наверх». Вперёд!",
           "Каждое решённое задание делает тебя сильнее. Давай попробуем ещё разок — у тебя точно выйдет!")
PRAISE = ("Внимательность, упорство и привычка не сдаваться — вот что приводит к пяти звёздам. Это всё про тебя!",
          "Твоя аккуратность и любопытство — вот секрет этого результата. Так держать!",
          "Ты умеешь думать, а не угадывать. Это суперсила, и она у тебя есть!")
ELITE = {
    "math": "Официально объявляем: тебя принимают в Тайный клуб Повелителей Чисел 🔢👑. Пароль для входа — «семью восемь пятьдесят шесть».",
    "en": "Поздравляем: ты почётный член Королевского английского клуба чаепития ☕🇬🇧. Мизинчик держим вверх!",
    "ru": "Тебя зачисляют в Орден Хранителей Запятых ✒️. Ни одна запятая не убежит от тебя!",
    "by": "Вітаем! Ты — ганаровы член Клуба Беларускай Мовы імя Зубра 🦬.",
}
ELITE_DEFAULT = "Тебя зачисляют в Академию Отличников имени Директора Фени 🎓🐱. Мантия и шапочка выдаются бесплатно!"


def collect(child) -> list[TopicRating]:
    rows = (Attempt.objects.filter(child=child, is_final=True, exercise__isnull=False)
            .order_by("-created_at")
            .values_list("exercise_id", "exercise__skill_id", "exercise__skill__title",
                         "exercise__skill__topic__unit__subject__code", "is_correct", "attempt_no",
                         "hints_used", "duration_ms"))
    seen_ex = set()
    per: dict[int, TopicRating] = {}
    weights: dict[int, list[float]] = {}
    for ex_id, skill_id, title, subj, ok, attempt_no, hints, dur in rows.iterator():
        if ex_id in seen_ex or skill_id is None:
            continue  # по каждому заданию берём только последний итоговый ответ
        seen_ex.add(ex_id)
        t = per.get(skill_id)
        if t is None:
            t = per[skill_id] = TopicRating(skill_id, title, subj or "", 0, 0, 0, 0, 0, 0)
            weights[skill_id] = []
        if t.solved >= WINDOW:
            continue
        w = answer_weight(ok, attempt_no or 1, hints or 0)
        t.solved += 1
        weights[skill_id].append(w)
        t.hints += 1 if (hints or 0) > 0 else 0
        if w == 1.0:
            t.first_try += 1
        elif ok:
            t.with_help += 1
        else:
            t.wrong += 1
            if dur and dur < 4000:
                t.fast_wrong += 1
        if w < 1.0:
            t.weak_exercises.append(ex_id)
    for sid, t in per.items():
        ws = weights[sid]
        t.score = sum(ws) / len(ws) if ws else 0.0
        t.stars = stars_for(t.score) if t.solved >= MIN_EVIDENCE else 0
    return list(per.values())


def _reasons(topics: list[TopicRating], seed: str) -> tuple[list[str], str]:
    lines = []
    for t in sorted(topics, key=lambda x: x.score)[:4]:
        lines.append(f"«{t.title}»: с первого раза — {t.first_try} из {t.solved}, с подсказкой — {t.with_help}, не получилось — {t.wrong}.")
    hints = sum(t.hints for t in topics)
    solved = sum(t.solved for t in topics) or 1
    fast = sum(t.fast_wrong for t in topics)
    wrong = sum(t.wrong for t in topics)
    if hints / solved >= 0.4:
        guess = _pick(GUESS_HINTS, seed)
    elif fast >= 2:
        guess = _pick(GUESS_FAST, seed)
    elif wrong / solved >= 0.4:
        guess = _pick(GUESS_WRONG, seed)
    else:
        guess = _pick(GUESS_MIXED, seed)
    return lines, guess


def build(child) -> dict:
    topics = collect(child)
    rated = [t for t in topics if t.stars]
    pending = sorted([t for t in topics if not t.stars], key=lambda t: -t.solved)
    seed = f"{child.pk}"
    rows = []
    for n in (5, 4, 3, 2, 1):
        items = sorted([t for t in rated if t.stars == n], key=lambda t: t.title)
        row = {"stars": n, "count": len(items), "topics": items, "pct": 0}
        if items:
            if n == 5:
                subj = items[0].subject
                row["praise"] = _pick(PRAISE, seed + "p")
                row["elite"] = ELITE.get(subj, ELITE_DEFAULT)
            else:
                lines, guess = _reasons(items, seed + str(n))
                row["reasons"] = lines
                row["guess"] = guess
                row["support"] = _pick(SUPPORT, seed + str(n) + "s")
        rows.append(row)
    total = len(rated) or 1
    for r in rows:
        r["pct"] = round(100 * r["count"] / total) if rated else 0
    avg = round(sum(t.stars for t in rated) / len(rated), 1) if rated else None
    return {"rows": rows, "pending": pending[:8], "avg": avg, "rated": len(rated), "min_evidence": MIN_EVIDENCE}


def redo_queue(child, skill, limit: int = 8) -> list[dict]:
    """Задания темы для повтора: сначала с плохим баллом, затем пропущенные (начатые, но без итога),
    затем добираем новыми заданиями темы, чтобы набралось хотя бы 3."""
    from apps.content.models import Exercise

    weak = []
    t = next((x for x in collect(child) if x.skill_id == skill.id), None)
    if t:
        weak = list(t.weak_exercises)
    finals = set(Attempt.objects.filter(child=child, is_final=True, exercise__skill=skill).values_list("exercise_id", flat=True))
    skipped = list(Attempt.objects.filter(child=child, is_final=False, exercise__skill=skill)
                   .exclude(exercise_id__in=finals).values_list("exercise_id", flat=True).distinct())
    ids = []
    for i in weak + skipped:
        if i not in ids:
            ids.append(i)
    published = set(Exercise.objects.filter(skill=skill, status="published").values_list("id", flat=True))
    ids = [i for i in ids if i in published][:limit]
    if len(ids) < 3:
        for i in Exercise.objects.filter(skill=skill, status="published").exclude(id__in=finals | set(ids)).order_by("difficulty", "id").values_list("id", flat=True)[: 3 - len(ids)]:
            ids.append(i)
    return [{"t": "ex", "id": i, "stage": "solo"} for i in ids]


def suggestion(child, today):
    """Что предложить повторить на главной. Чем ниже оценка темы, тем чаще: 1–2★ — каждый день,
    3★ — через день, 4★ — раз в три дня. Подобные задания — те, где был плохой балл или пропуск."""
    rated = sorted((t for t in collect(child) if t.stars and t.stars < 5 and t.weak_exercises),
                   key=lambda t: (t.stars, t.score))
    every = {1: 1, 2: 1, 3: 2, 4: 3}
    for t in rated:
        if today.toordinal() % every[t.stars] == 0:
            return t
    return None
