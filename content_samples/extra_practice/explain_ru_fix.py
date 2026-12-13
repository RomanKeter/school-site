"""Дополняет слишком короткие explain у старых заданий по русскому языку (идемпотентно)."""
import json, re, sys
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent.parent
FIX = {
 "ru.sy.ba.ex1": "Подлежащее отвечает на вопрос «кто? что?». Кто весело лает? — Мася. Значит, подлежащее — слово «Мася».",
 "ru.pu.sp.ex7": "Если слова автора стоят перед прямой речью, после них ставится двоеточие: Мася сказала: «Привет!» Прямая речь пишется в кавычках с большой буквы.",
 "ru.lx.me.ex10": "Сооружение, по которому переходят через реку, называется «мост». Слова «дом» и «дорога» обозначают другое.",
 "ru.lx.fi.ex9": "«Каменный дом» — это дом, построенный из настоящего камня. Слово «каменный» здесь в прямом значении (о каменном сердце говорят в переносном).",
 "ru.ph.co.ex1": "У звука [п] звонкая пара — [б]: оба произносятся губами, только [б] со звуком голоса. Пара: б — п.",
 "ru.ph.co.ex15": "У звонкого [ж] глухая пара — [ш]: [ж] произносится с голосом, [ш] без голоса. Пара: ж — ш.",
 "ru.ph.le.ex8": "В алфавите буквы идут по порядку: …, к, л, м, … Значит, после «к» идёт «л».",
 "ru.ph.le.ex12": "Алфавит идёт по порядку: а, б, в, г, д. Пропущена буква «г».",
}
STRESS = re.compile(r"^(.+)\.$")


def main():
    n = 0
    for f in sorted(SAMPLES.glob("ru_*.json")):
        d = json.loads(f.read_text(encoding="utf-8")); ch = False
        for u in (d["units"] if "units" in d else [d]):
            for t in u.get("topics", []):
                for s in t.get("skills", []):
                    for e in s.get("exercises", []):
                        p = e["payload"]; ex = (p.get("explain") or "").strip()
                        new = None
                        if e["key"] in FIX: new = FIX[e["key"]]
                        elif len(ex) < 15 and e["key"].startswith("ru.ph.st."):
                            w = ex.rstrip(".")
                            new = f"Правильное ударение: {w}. Это слово нужно запомнить; если сомневаешься, проверь в орфоэпическом словаре."
                        if new and p.get("explain") != new:
                            p["explain"] = new; p["solution_steps"] = [new]; ch = True; n += 1
        if ch: f.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ru explain дополнено:", n)


if __name__ == "__main__":
    main()
