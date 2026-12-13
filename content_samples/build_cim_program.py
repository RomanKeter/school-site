"""Собирает cim_program.json (ЧиМ 5 класс по программе 2023) из content_samples/cim_src/*.py."""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "cim_src"))
sys.path.insert(0, HERE)

from _lib import K  # noqa: E402
from p0 import P0  # noqa: E402
from p1b import P1  # noqa: E402
from p2 import P2  # noqa: E402
from p3c import P3  # noqa: E402
from more_ex import EXTRA, HINT_PATCH  # noqa: E402

UNITS = [P0, P1, P2, P3]


def apply_more(units):
    """Добавляет задания из more_ex.py и подсказки 1 уровня, которые не раскрывают ответ."""
    for u in units:
        for t in u["topics"]:
            for s in t["skills"]:
                existing = {e["key"] for e in s["exercises"]}
                for e in s["exercises"]:
                    _patch_hint(e)
                for e in EXTRA.get(s["key"], []):
                    if e["key"] not in existing:
                        s["exercises"].append(copy.deepcopy(e))
                        existing.add(e["key"])


def _patch_hint(e):
    text = HINT_PATCH.get(e.get("key"))
    if not text:
        return
    hints = e["payload"].setdefault("hints", [{"level": 1, "text": ""}])
    if hints:
        hints[0]["text"] = text
        hints[0]["level"] = 1
    else:
        e["payload"]["hints"] = [{"level": 1, "text": text}]


def apply_kid_layer(data):
    """Тот же слой, что kidify.py, но только для cim_program.json — чужие предметы не трогаем."""
    import collections
    import kidify

    K_all = kidify.load_overlays()
    items = data["units"]
    orig_rule, exs, we_main, title = {}, collections.defaultdict(list), {}, {}
    for it, s in kidify.iter_skills(items):
        k = s["key"]
        we = s.get("worked_example") or {}
        dr = (we.get("deeper") or {}).get("rule")
        src = dr if dr is not None else s.get("rule_card", "")
        if k in K_all and src and src != K_all[k]["r"] and k not in orig_rule:
            orig_rule[k] = src
        exs[k] += [(it["subject"], e) for e in s.get("exercises", [])]
        if we.get("steps") and len(we["steps"]) > len((we_main.get(k) or {}).get("steps", [])):
            we_main[k] = {
                "title": we.get("title", ""),
                "steps": we["steps"],
                **({"model": we["model"]} if "model" in we else {}),
            }
        title.setdefault(k, s.get("title", ""))
    for it, s in kidify.iter_skills(items):
        k, subj = s["key"], it["subject"]
        for e in s.get("exercises", []):
            kidify.vary_prompt(e)
            p = e.setdefault("payload", {})
            if p.get("explain"):
                p["explain"] = kidify.highlight(p["explain"], subj)
            for h in p.get("hints", []) or []:
                h["text"] = kidify.highlight(h.get("text", ""), subj)
            if p.get("solution_steps"):
                p["solution_steps"] = [
                    kidify.highlight(x, subj) if isinstance(x, str) else x
                    for x in p["solution_steps"]
                ]
            _patch_hint(e)
        if k not in K_all:
            continue
        o = K_all[k]
        s["description"] = o["s"]
        s["rule_card"] = o["r"]
        we = dict(we_main.get(k) or s.get("worked_example") or {})
        we["steps"] = [kidify.highlight(x, subj) for x in we.get("steps", [])]
        we["hook"] = o["h"]
        we["simpler"] = kidify.make_simpler(k, subj, o, title[k], exs[k], orig_rule.get(k, ""))
        we["deeper"] = kidify.make_deeper(subj, orig_rule.get(k), exs[k])
        s["worked_example"] = we


def main():
    apply_more(UNITS)
    data = {"format_version": 1, "units": UNITS}
    apply_kid_layer(data)
    path = os.path.join(HERE, "cim_program.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    n_sk = sum(len(t["skills"]) for u in UNITS for t in u["topics"])
    n_ex = sum(len(s["exercises"]) for u in UNITS for t in u["topics"] for s in t["skills"])
    print(f"cim_program.json: {len(UNITS)} units, {n_sk} skills, {n_ex} exercises")


if __name__ == "__main__":
    main()
