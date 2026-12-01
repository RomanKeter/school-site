"""Генератор контента «Человек и мир», 5 класс (этап 3-cim). Запуск: python content_samples/build_cim_samples.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _cim_lib import write  # noqa: E402

OUT = Path(__file__).resolve().parent
PARTS = []
try:
    from _cim_u1 import U1
    PARTS += [("cim_nature.json", U1)]
    from _cim_u2 import U2
    PARTS += [("cim_safety.json", U2)]
except ImportError as e:  # во время сборки по частям
    print("skip:", e)

if __name__ == "__main__":
    tot_s = tot_e = 0
    for name, data in PARTS:
        n = write(OUT / name, data)
        s = sum(len(t["skills"]) for t in data["topics"])
        tot_s += s; tot_e += n
        print(f"{name}: {s} навыков, {n} заданий")
    print(f"Итого: {tot_s} навыков, {tot_e} заданий")
