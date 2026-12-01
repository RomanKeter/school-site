"""Собирает cim_program.json (ЧиМ 5 класс по программе 2023) из content_samples/cim_src/*.py."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "cim_src"))

from _lib import K  # noqa: E402
from p0 import P0  # noqa: E402
from p1b import P1  # noqa: E402
from p2 import P2  # noqa: E402
from p3c import P3  # noqa: E402

UNITS = [P0, P1, P2, P3]


def main():
    path = os.path.join(HERE, "cim_program.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"format_version": 1, "units": UNITS}, f, ensure_ascii=False, indent=1)
    n_sk = sum(len(t["skills"]) for u in UNITS for t in u["topics"])
    n_ex = sum(len(s["exercises"]) for u in UNITS for t in u["topics"] for s in t["skills"])
    print(f"cim_program.json: {len(UNITS)} units, {n_sk} skills, {n_ex} exercises")


if __name__ == "__main__":
    main()
