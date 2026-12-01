"""Детский язык (D-901..D-905): переводит весь контент 5 класса на язык 10-летних.

Запуск:  python content_samples/kidify.py        (идемпотентно, можно гонять повторно)

Что делает с каждым навыком (overlay из content_samples/kid/_kid_*.py и cim_src):
  description            ← «Мася: коротко» (s) — 1–2 строки с разметкой
  rule_card              ← новая карточка «Главное» (r): короткие строки, ==правило==, ++пример++, !!ловушка!!
  worked_example.hook    ← эмоциональный крючок (h) — вопрос/интрига в начале разбора
  worked_example.simpler ← кнопка «Понятнее»: аналогия + квест-карточка (цель / чит-код / ловушка / проверь себя)
  worked_example.deeper  ← кнопка «Подробнее»: правило «как в учебнике» + 3 решённых примера + совет
Задания: однотипные формулировки разнообразятся, в объяснениях и подсказках выделяется главное.
Структура (ключи, типы, ответы) не меняется — формат импорта прежний (format_version 1).
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "kid"))
sys.path.insert(0, str(HERE / "cim_src"))

MARK = re.compile(r"==|\+\+|!!|\*\*")
HARSH_FIX = {"ошибку": "ловушку", "ошибка": "ловушка", "ошибки": "ловушки", "Ошибка": "Ловушка",
             "неправильно": "не так", "Неправильно": "Не так", "неверно": "не так", "Неверно": "Не так"}

PROMPT_VARIANTS = {
    "Вставь пропущенную букву": ["Вставь пропущенную букву", "Какая буква спряталась?", "Верни букву на место",
                                 "Найди потерянную букву"],
    "Устаў прапушчаную літару": ["Устаў прапушчаную літару", "Якая літара схавалася?", "Вярні літару на месца",
                                 "Знайдзі згубленую літару"],
    "Вставь пропущенные буквы": ["Вставь пропущенные буквы", "Каких букв не хватает?", "Верни буквы на место"],
    "Устаў прапушчаныя літары": ["Устаў прапушчаныя літары", "Якіх літар не хапае?", "Вярні літары на месца"],
    "Выбери окончание": ["Выбери окончание", "Какое окончание подходит?", "Подбери окончание-«хвостик»"],
}

GLOSSARY = {
    "ru": ["словарное слово", "проверочное слово", "проверочное", "безударн\\w*", "ударени\\w*", "приставк\\w*",
           "суффикс\\w*", "корн[еяю]\\w*", "корень", "окончани\\w*", "однородн\\w+", "обращени\\w*",
           "подлежащ\\w+", "сказуем\\w+", "чередовани\\w*", "мягкий знак", "твёрдый знак",
           "звонк\\w+", "глух\\w+", "склонени\\w*", "спряжени\\w*", "падеж\\w*"],
    "by": ["яканне", "аканне", "дзеканне", "цеканне", "апостраф\\w*", "мяккі знак", "прыстаўк\\w*",
           "суфікс\\w*", "канчат\\w+", "корань", "націск\\w*", "ненаціскн\\w+", "аднародн\\w+", "зварот\\w*",
           "дзейнік\\w*", "выказнік\\w*", "склон\\w*", "скланенн\\w*", "спражэнн\\w*"],
    "math": ["НОД", "НОК", "делител\\w+", "кратн\\w+", "простое", "составное", "числител\\w+", "знаменател\\w+",
             "периметр\\w*", "площад\\w+", "объём\\w*", "разряд\\w*", "округл\\w+", "степен\\w+"],
    "en": [],
    "cim": [],
}

SUBJECT_TIP = {
    "math": "Реши один такой пример завтра и через 3 дня — так правило «прилипнет» надолго.",
    "ru": "Завтра вспомни правило без подсказки и придумай свой пример — это лучшая тренировка памяти.",
    "by": "Заўтра паспрабуй успомніць правіла без падказкі і прыдумай свой прыклад.",
    "en": "Скажи вслух 3 своих примера сегодня и ещё раз через 2 дня — так слова и правила запоминаются.",
    "cim": "Расскажи это кому-нибудь дома за 1 минуту — если получилось, ты действительно понял.",
}
GOAL = {"by": "Мэта", "default": "Цель"}


def load_overlays():
    K = {}
    for m in ("_kid_math", "_kid_ru", "_kid_en", "_kid_by", "_kid_cim"):
        K.update(__import__(m).K)
    import build_cim_program  # noqa: F401  — заполняет _lib.K
    from _lib import K as KC
    K.update(KC)
    return K


def content_files():
    for f in sorted(HERE.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("format_version") != 1:
            continue
        items = data["units"] if "units" in data else [data]
        items = [i for i in items if "unit" in i]
        if items:
            yield f, data, items


def iter_skills(items):
    for it in items:
        for t in it.get("topics", []):
            for s in t.get("skills", []):
                yield it, s


def strip_marks(t):
    return re.sub(r"==|\+\+|!!|\*\*", "", str(t or ""))


def _pick(seed, options):
    h = int(hashlib.md5(seed.encode()).hexdigest(), 16)
    return options[h % len(options)]


def q_text(e):
    """Текст вопроса для решённого примера / самопроверки (с самим словом или предложением)."""
    p = e.get("payload", {})
    q = strip_marks(p.get("prompt", "")).replace("___", "…").strip()
    t = e.get("type")
    if t == "audio_text_choice":
        return ""
    if t == "dictation" and p.get("say"):
        return f"{q}: «{p['say']}»"
    if t == "fill_letters" and len(p.get("parts", [])) == 2:
        return f"{q}: {p['parts'][0]}…{p['parts'][1]}"
    if t == "punctuation" and p.get("words"):
        return f"{q.split(':')[0]}: {' '.join(p['words'])}"
    if t == "morphemes" and p.get("word"):
        return f"{q}: {p['word']}"
    if t in ("categorize", "matching", "drag_order", "step_by_step"):
        return ""
    return q


def answer_text(e):
    p, a = e.get("payload", {}), e.get("answer", {})
    t = e.get("type")
    if t == "fill_letters" and len(p.get("parts", [])) == 2 and a.get("correct"):
        opts = {o["id"]: o.get("text", "") for o in p.get("options", [])}
        return p["parts"][0] + "".join(opts.get(c, c) for c in a["correct"]) + p["parts"][1]
    if t == "punctuation" and p.get("words"):
        w = list(p["words"])
        for c in a.get("commas", []):
            if 0 <= c < len(w):
                w[c] += ","
        return " ".join(w)
    if t == "morphemes":
        return strip_marks(p.get("explain", ""))
    if "correct" in a and p.get("options"):
        opts = {o["id"]: o.get("text", "") for o in p["options"]}
        return ", ".join(strip_marks(opts.get(c, "")) for c in a["correct"])
    if "value" in a:
        v = str(a["value"])
        return v.replace(".", ",") if re.fullmatch(r"-?\d+\.\d+", v) else v
    return ""


def wrong_option(e):
    p, a = e.get("payload", {}), e.get("answer", {})
    if e.get("type") not in ("single_choice", "fill_blank_choice") or not p.get("options"):
        return None
    wrong = [o for o in p["options"] if o["id"] not in a.get("correct", [])]
    return strip_marks(wrong[0]["text"]) if wrong else None


def why_text(e):
    p = e.get("payload", {})
    if p.get("explain"):
        return p["explain"]
    steps = p.get("solution_steps") or []
    if steps and isinstance(steps[0], str):
        return " ".join(steps[:2])
    hints = p.get("hints") or []
    return hints[-1]["text"] if hints else ""


def defuse(t):
    for a, b in HARSH_FIX.items():
        t = re.sub(rf"(?<!\w){a}(?!\w)", b, t)
    return t


def repair(text):
    """Чинит авто-разметку прошлых прогонов: предлог «ў» и длинные «ответы» с двоеточием/запятой."""
    t = re.sub(r"==([ўьъ])==", r"\1", text)
    m = re.match(r"^\+\+([^+]*[:,][^+]*)\+\+ — ", t)
    if m:
        t = m.group(1) + t[m.end() - 3:]
    return t


def highlight(text, subj):
    """Только для текста без разметки: «ответ — объяснение» → ++ответ++; термины → ==термин==."""
    text = repair(text or "")
    if not text or MARK.search(text):
        return defuse(text)
    t = text
    m = re.match(r"^([^—\n.!?:,;]{1,32}?) — (.+)$", t, re.S)
    if m and len(m.group(1).split()) <= 4 and "_" not in m.group(1):
        t = f"++{m.group(1)}++ — {m.group(2)}"
    for term in GLOSSARY.get(subj, []):
        rx = re.compile(rf"(?<![\w=+])({term})(?![\w=+])", re.I)
        new, n = rx.subn(r"==\1==", t, count=1)
        if n:
            t = new
            break
    return defuse(t)


def vary_prompt(e):
    p = e.get("payload", {})
    pr = p.get("prompt")
    if not isinstance(pr, str):
        return
    for base, variants in PROMPT_VARIANTS.items():
        if pr.startswith(base) and not any(pr.startswith(v) for v in variants[1:]):
            p["prompt"] = _pick(e["key"], variants) + pr[len(base):]
            return


def first_trap(r, old_rule):
    m = re.search(r"!!(.+?)!!", r or "")
    if m:
        return m.group(1)
    m = re.search(r"(Исключени[ея]|Ловушка|Внимание|Запомни)[:\s]+([^.\n]+)", strip_marks(old_rule or ""))
    if m:
        return m.group(2).strip()
    return ""


def build(K):
    files = list(content_files())
    # 1) глобальные данные по навыкам (навык может встречаться в нескольких файлах)
    orig_rule, exs, we_main, title = {}, collections.defaultdict(list), {}, {}
    for f, data, items in files:
        for it, s in iter_skills(items):
            k = s["key"]
            we = s.get("worked_example") or {}
            dr = (we.get("deeper") or {}).get("rule")
            src = dr if dr is not None else s.get("rule_card", "")
            if k in K and src and src != K[k]["r"] and k not in orig_rule:
                orig_rule[k] = src
            exs[k] += [(it["subject"], e) for e in s.get("exercises", [])]
            if we.get("steps") and len(we["steps"]) > len((we_main.get(k) or {}).get("steps", [])):
                we_main[k] = {"title": we.get("title", ""), "steps": we["steps"], **({"model": we["model"]} if "model" in we else {})}
            title.setdefault(k, s.get("title", ""))
    # 2) запись
    stats = collections.Counter()
    for f, data, items in files:
        for it, s in iter_skills(items):
            k, subj = s["key"], it["subject"]
            for e in s.get("exercises", []):
                vary_prompt(e)
                p = e.setdefault("payload", {})
                if p.get("explain"):
                    p["explain"] = highlight(p["explain"], subj)
                for h in p.get("hints", []) or []:
                    h["text"] = highlight(h.get("text", ""), subj)
                if p.get("solution_steps"):
                    p["solution_steps"] = [highlight(x, subj) if isinstance(x, str) else x for x in p["solution_steps"]]
                stats["exercises"] += 1
            if k not in K:
                stats["no_overlay"] += 1
                continue
            o = K[k]
            s["description"] = o["s"]
            s["rule_card"] = o["r"]
            we = dict(we_main.get(k) or s.get("worked_example") or {})
            we["steps"] = [highlight(x, subj) for x in we.get("steps", [])]
            we["hook"] = o["h"]
            we["simpler"] = make_simpler(k, subj, o, title[k], exs[k], orig_rule.get(k, ""))
            we["deeper"] = make_deeper(subj, orig_rule.get(k), exs[k])
            s["worked_example"] = we
            stats["skills"] += 1
        f.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        stats["files"] += 1
    return stats


def make_simpler(k, subj, o, ttl, ex_list, old_rule):
    hints = collections.Counter(h["text"] for _, e in ex_list for h in (e.get("payload", {}).get("hints") or [])[:1])
    cheat = ""
    if hints:
        common = [t for t, n in hints.most_common() if n >= 2]
        cheat = common[0] if common else min(hints, key=len)
    trap = first_trap(o["r"], old_rule)
    if not trap:
        for _, e in ex_list:
            w, q = wrong_option(e), q_text(e)
            if w and q and answer_text(e) and len(w) < 60 and len(q) < 90:
                trap = (f"«{q}» — легко выбрать «{w}», а верно ++{answer_text(e)}++." if subj != "by"
                        else f"«{q}» — лёгка выбраць «{w}», а правільна ++{answer_text(e)}++.")
                break
    check = None
    for _, e in sorted(ex_list, key=lambda x: x[1].get("difficulty", 1)):
        if e.get("type") in ("single_choice", "fill_blank_choice", "number_input", "fill_letters", "text_input") and answer_text(e):
            if q_text(e):
                check = {"q": q_text(e), "a": answer_text(e), "why": strip_marks(why_text(e))}
                break
    return {"analogy": o["a"], "goal": (GOAL["by"] if subj == "by" else GOAL["default"]) + ": " + ttl,
            "cheat": defuse(cheat), "trap": defuse(trap), "check": check}


def make_deeper(subj, old_rule, ex_list):
    ex_sorted = sorted(ex_list, key=lambda x: -x[1].get("difficulty", 1))
    examples, seen = [], set()
    for _, e in ex_sorted:
        q = q_text(e)
        a, why = answer_text(e), why_text(e)
        if not q or not a or q in seen or len(q) > 220:
            continue
        seen.add(q)
        examples.append({"q": q, "a": a, "why": highlight(why, subj) if why else ""})
        if len(examples) == 3:
            break
    rule = defuse(old_rule) if old_rule else ""
    if rule and "\n" not in rule and not MARK.search(rule):
        rule = "\n".join(x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[А-ЯЁA-ZІЎ«(])", rule) if x.strip())
    return {"rule": rule, "examples": examples, "tip": SUBJECT_TIP.get(subj, "")}


if __name__ == "__main__":
    print(dict(build(load_overlays())))
