"""Добавляет в en_program.json грамматику юнита 4 (in/on/at со временем) — идемпотентно.
Builder build_en_program.py отстаёт от размеченного JSON, поэтому правим JSON напрямую."""
import json
from pathlib import Path

P = Path(__file__).parent / "en_program.json"


def H(*t):
    return [{"level": i + 1, "text": x} for i, x in enumerate(t)]


def ch(key, prompt, correct, hint, explain, diff=1, opts=("in", "on", "at"), typ="fill_blank_choice"):
    opts = list(opts)
    return {"key": key, "type": typ, "difficulty": diff, "est_seconds": 30,
            "payload": {"prompt": prompt, "options": [{"id": chr(97 + i), "text": o} for i, o in enumerate(opts)],
                        "hints": H(hint), "explain": explain},
            "answer": {"correct": [chr(97 + opts.index(correct))]}}


EX = [
    ch("en.gr.tp.ex1", "My birthday is ___ May.", "in", "Месяц → ==in==.", "Месяц — ++in May++."),
    ch("en.gr.tp.ex2", "We have English ___ Monday.", "on", "День недели → ==on==.", "День недели — ++on Monday++."),
    ch("en.gr.tp.ex3", "The party starts ___ 5 o'clock.", "at", "Точное время → ==at==.", "Время — ++at 5 o'clock++."),
    ch("en.gr.tp.ex4", "We give presents ___ Christmas.", "at", "Праздник целиком → ==at==.", "++at Christmas++ — на Рождество."),
    ch("en.gr.tp.ex5", "It snows ___ winter.", "in", "Время года → ==in==.", "++in winter++ — зимой."),
    ch("en.gr.tp.ex6", "My cousin was born ___ 2015.", "in", "Год → ==in==.", "Год — ++in 2015++."),
    ch("en.gr.tp.ex7", "We celebrate ___ New Year's Day.", "on", "Конкретный день праздника (Day) → ==on==.", "++on New Year's Day++ — это день, поэтому on."),
    ch("en.gr.tp.ex8", "Mum's birthday is ___ 8th March.", "on", "Дата → ==on==.", "Дата — ++on 8th March++.", diff=2),
    ch("en.gr.tp.ex9", "We decorate the tree ___ December.", "in", "Месяц → ==in==.", "++in December++.", diff=2),
    ch("en.gr.tp.ex10", "Children get chocolate eggs ___ Easter.", "at", "Праздник → ==at==.", "++at Easter++ — на Пасху.", diff=2),
    ch("en.gr.tp.ex11", "Which is correct?", "on Sunday", "День недели → on.", "Правильно: ++on Sunday++.", diff=2,
       opts=("on Sunday", "in Sunday", "at Sunday"), typ="single_choice"),
    ch("en.gr.tp.ex12", "Which is correct?", "at 7 o'clock", "Время на часах → at.", "Правильно: ++at 7 o'clock++.", diff=2,
       opts=("in 7 o'clock", "at 7 o'clock", "on 7 o'clock"), typ="single_choice"),
    ch("en.gr.tp.ex13", "We go to the cinema ___ the evening.", "in", "Часть дня → ==in the morning / in the evening==.",
       "++in the evening++ — вечером. Но: !!at night!!.", diff=3),
    ch("en.gr.tp.ex14", "Owls hunt ___ night.", "at", "Исключение: ==at night==.", "Запомни: ++at night++ — ночью.", diff=3),
    ch("en.gr.tp.ex15", "Which is correct?", "on my birthday", "«Мой день рождения» — это день → on.",
       "++on my birthday++ — в мой день рождения.", diff=3,
       opts=("in my birthday", "at my birthday", "on my birthday"), typ="single_choice"),
]

SKILL = {
    "key": "en.gr.time_prep", "title": "in / on / at со временем и праздниками", "order": 0,
    "description": "==on== — с днём и датой, ==in== — с месяцем и годом, ==at== — с праздником и временем.",
    "rule_card": "==in== ++November, in 2026, in winter, in the morning++.\n==on== ++Monday, on New Year's Day, on 1st January, on my birthday++.\n==at== ++Christmas, at Easter, at 7 o'clock, at night++.\n!!on New Year's Day, но at New Year!!",
    "worked_example": {"title": "Как сказать «в понедельник», «в мае» и «в 5 часов»?",
                       "steps": ["Понедельник — это **день** → ==on Monday==.",
                                 "Май — это **месяц** → ==in May==.",
                                 "5 часов — это **точка** на часах → ==at 5 o'clock==."]},
    "exercises": EX,
}
TOPIC = {"key": "en.u4.grammar", "title": "Грамматика юнита 4: in / on / at", "order": 2,
         "textbook_refs": ["Unit 4, Grammar secret"], "keywords": ["in", "on", "at", "Christmas"], "synonyms": [],
         "skills": [SKILL]}


def main():
    d = json.loads(P.read_text(encoding="utf-8"))
    u4 = next(u for u in d["units"] if u["unit"]["key"] == "en.g5.unit4")
    u4["topics"] = [t for t in u4["topics"] if t["key"] != "en.u4.grammar"] + [TOPIC]
    P.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("en.gr.time_prep:", len(EX), "exercises")


if __name__ == "__main__":
    main()
