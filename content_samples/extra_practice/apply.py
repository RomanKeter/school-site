"""Добавляет тренировочные задания из *_extra.py в content_samples/*.json (идемпотентно, по ключам).
Запуск: python content_samples/extra_practice/apply.py [math ru by en cim]"""
import importlib, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLES = HERE.parent
sys.path.insert(0, str(HERE))

ORDER = {  # порядок импорта как в seed_demo.py (навык берём из последнего файла, где он описан)
 "math": ["math_naturals.json","math_divisibility_more.json","math_expressions.json","math_fractions_more.json","math_fractions_q3.json","math_geometry.json"],
 "en": ["en_words.json","en_program.json"],
 "ru": ["ru_repeat.json","ru_grammar.json","ru_text.json","ru_phonetics.json","ru_orthography.json","ru_orthography2.json","ru_lexis.json","ru_dictation.json"],
 "by": ["by_repeat.json","by_text.json","by_phonetics.json","by_lexis.json","by_syntax.json","by_dictation.json"],
 "cim": ["cim_program.json","cim_nature.json","cim_safety.json"],
}
LEGACY_FIRST = {"math": ["math_divisibility.json", "math_fractions.json"]}  # не трогаем (тест ждёт ровно 49 заданий)


def skills_of(data):
    units = data["units"] if "units" in data else [data]
    for u in units:
        for t in u.get("topics", []):
            for s in t.get("skills", []):
                yield s


def run(subj, extra):
    files = {f: json.loads((SAMPLES / f).read_text(encoding="utf-8")) for f in ORDER[subj]}
    where = {}
    for f in ORDER[subj]:
        for s in skills_of(files[f]):
            where[s["key"]] = (f, s)  # последний выигрывает
    added = 0
    changed = set()
    for skill, exs in extra.items():
        if skill not in where:
            raise SystemExit(f"навык не найден: {skill}")
        f, s = where[skill]
        have = {e["key"] for e in s.setdefault("exercises", [])}
        for e in exs:
            if e["key"] in have: continue
            s["exercises"].append(e); added += 1; changed.add(f)
    for f in changed:
        (SAMPLES / f).write_text(json.dumps(files[f], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(subj, "добавлено", added, "файлов изменено", sorted(changed))


if __name__ == "__main__":
    for subj in (sys.argv[1:] or ["math"]):
        mod = importlib.import_module(f"{subj}_extra")
        run(subj.rstrip("0123456789"), mod.X)
