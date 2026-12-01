"""Помощники генератора «Человек и мир» по программе 2023 (D-900). Тексты — детским языком (D-901)."""
import json


def SC(prompt, right, wrong, explain, hint=None):
    opts = [right] + list(wrong)
    return {"type": "single_choice", "est_seconds": 30,
            "payload": {"prompt": prompt, "options": [{"id": f"o{i}", "text": t} for i, t in enumerate(opts)],
                        "explain": explain, "hints": [{"level": 1, "text": hint}] if hint else []},
            "answer": {"correct": ["o0"]}}


def NUM(prompt, value, explain, hint=None):
    return {"type": "number_input", "est_seconds": 40,
            "payload": {"prompt": prompt, "explain": explain, "hints": [{"level": 1, "text": hint}] if hint else []},
            "answer": {"value": value}}


def CAT(prompt, buckets, explain, hint=None):
    items, ans, bl = [], {}, []
    for i, (title, words) in enumerate(buckets.items()):
        bid = f"b{i}"
        bl.append({"id": bid, "title": title})
        ans[bid] = list(words)
        items += [{"id": w, "text": w} for w in words]
    items.sort(key=lambda x: x["text"].lower())
    return {"type": "categorize", "est_seconds": 60,
            "payload": {"prompt": prompt, "items": items, "buckets": bl, "explain": explain,
                        "hints": [{"level": 1, "text": hint}] if hint else []},
            "answer": {"buckets": ans}}


K = {}


def skill(key, prefix, title, h, s, a, r, ex_title, steps, exercises, hint):
    K[key] = dict(h=h, s=s, a=a, r=r)
    out = []
    n = len(exercises)
    for i, e in enumerate(exercises, 1):
        e = dict(e)
        e["key"] = f"{prefix}.ex{i}"
        e["difficulty"] = 1 if i <= n / 3 else (2 if i <= 2 * n / 3 else 3)
        p = e["payload"]
        if not p.get("hints"):
            p["hints"] = [{"level": 1, "text": hint}]
        p.setdefault("solution_steps", [p["explain"]])
        out.append(e)
    return {"key": key, "title": title, "description": s, "rule_card": r,
            "worked_example": {"title": ex_title, "steps": steps}, "prerequisites": [], "exercises": out}


def topic(key, title, skills):
    return {"key": key, "title": title, "synonyms": [], "keywords": [], "skills": skills}


def unit(key, title, order, quarter, topics):
    return {"format_version": 1, "subject": "cim",
            "unit": {"key": key, "title": title, "grade": 5, "quarter": quarter, "order": order}, "topics": topics}
