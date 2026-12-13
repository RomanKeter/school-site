#!/usr/bin/env python
"""Валидатор тренировочного контента.
Запуск (из корня проекта):  DJANGO_SETTINGS_MODULE=config.settings DJANGO_SECRET_KEY=x python content_samples/extra_practice/validate_content.py [--min 15] [--strict-all]
Проверяет: JSON разбирается; ключи заданий/навыков уникальны; у каждого навыка >= MIN заданий (по всем файлам);
поля по типам; чекер принимает записанный ответ; подсказка 1 уровня не содержит ответа;
разметка парная; у новых заданий (ключ вида *.gNN) есть explain и solution_steps;
математические ответы пересчитываются независимо (verify из tests/test_math_content.py).
Код выхода 1, если есть ошибки."""
import argparse, collections, glob, json, os, re, sys
from pathlib import Path

ROOT = Path(os.environ["EX_ROOT"]).resolve() if os.environ.get("EX_ROOT") else (Path.cwd() if (Path.cwd()/"manage.py").exists() else Path(__file__).resolve().parents[2])
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DJANGO_SECRET_KEY", "x")
os.environ.setdefault("DJANGO_DEBUG", "1")
import django; django.setup()
from apps.learning.checkers import check

NEW = re.compile(r"\.g\d\d$")
TYPES = {"single_choice","number_input","equation","fraction_input","categorize","matching","drag_order","step_by_step",
         "fill_letters","punctuation","morphemes","dictation","letter_tiles","text_input","fill_blank_choice","audio_text_choice","flashcard"}


def load_all():
    errors = []; rows = []  # rows: (subject, file, skill_key, exercise)
    for f in sorted(glob.glob(str(ROOT / "content_samples" / "*.json"))):
        name = os.path.basename(f)
        try:
            d = json.loads(Path(f).read_text(encoding="utf-8"))
        except Exception as ex:
            errors.append(f"{name}: JSON не разбирается: {ex}"); continue
        if "unit" not in d and "units" not in d: continue
        for u in (d["units"] if "units" in d else [d]):
            for t in u.get("topics", []):
                for s in t.get("skills", []):
                    for e in s.get("exercises", []):
                        rows.append((u["subject"], name, s["key"], e))
    return errors, rows


def given_from_answer(ex):
    typ, ans, p = ex["type"], ex["answer"], ex.get("payload", {})
    if typ in ("single_choice", "fill_blank_choice", "fill_letters", "audio_text_choice"): return {"id": ans["correct"][0]}
    if typ in ("number_input","equation","letter_tiles","text_input","fraction_input","dictation"): return {"value": ans.get("value")}
    if typ == "matching": return {"pairs": dict(ans["pairs"])}
    if typ == "drag_order": return {"order": list(ans["order"])}
    if typ == "categorize": return {"buckets": {k: list(v) for k, v in ans["buckets"].items()}}
    if typ == "step_by_step": return {"steps": [s["answer"] if isinstance(s, dict) else s for s in ans["steps"]]}
    return None


def answer_texts(ex):
    typ, ans, p = ex["type"], ex["answer"], ex.get("payload", {})
    if "value" in ans: return [str(ans["value"])]
    if typ in ("single_choice","fill_blank_choice","audio_text_choice","fill_letters") and "correct" in ans:
        opts = {o["id"]: o["text"] for o in p.get("options", [])}
        return [opts.get(i, i) for i in ans["correct"]]
    return []


def leaks(text, ans):
    t = text.lower().replace("\u00a0", " ")
    a = ans.lower().strip().replace("\u00a0", " ")
    if not a: return False
    if re.fullmatch(r"[\d\s,./+−-]+", a):
        pat = r"(?<![\d,./])" + re.escape(a) + r"(?![\d,/]|[.,]\d)"
        return re.search(pat, t) is not None
    if len(a) < 4: return False  # короткие слова/буквы слишком часто есть в тексте подсказки
    return a in t


def validate(min_n, strict_all):
    errors, rows = load_all()
    warns = []
    by_skill = collections.defaultdict(list)
    seen = {}
    for subj, f, sk, e in rows:
        by_skill[(subj, sk)].append(e)
        k = e.get("key")
        if k in seen: errors.append(f"дубль ключа задания {k} ({f} и {seen[k]})")
        seen[k] = f
    # типоспецифичные проверки
    try:
        sys.path.insert(0, str(ROOT))
        from tests.test_math_content import run_verify, _matches
    except Exception as ex:
        run_verify = _matches = None; errors.append(f"не удалось подключить verify из tests: {ex}")
    verified = 0
    for subj, f, sk, e in rows:
        k = e.get("key", "?"); new = bool(NEW.search(k)); typ = e.get("type"); p = e.get("payload", {})
        if typ not in TYPES: errors.append(f"{k}: неизвестный тип {typ}"); continue
        for fld in ("difficulty","est_seconds"):
            if not isinstance(e.get(fld), int): errors.append(f"{k}: нет {fld}")
        if e.get("difficulty") not in (1,2,3): errors.append(f"{k}: difficulty {e.get('difficulty')}")
        if not p.get("prompt") and typ not in ("dictation",): errors.append(f"{k}: пустой prompt")
        hs = p.get("hints", [])
        if not hs: errors.append(f"{k}: нет подсказок")
        for i, h in enumerate(hs):
            if h.get("level") != i + 1 or not h.get("text"): errors.append(f"{k}: подсказки по уровням 1..N, ошибка в #{i+1}")
        if len(hs) > 3: errors.append(f"{k}: подсказок больше 3")
        if new and len(hs) < 2: errors.append(f"{k}: у нового задания нужно >=2 подсказок")
        # поля по типам
        try:
            if typ in ("single_choice","fill_blank_choice","audio_text_choice"):
                ids = [o["id"] for o in p["options"]]
                if len(set(ids)) != len(ids) or len(ids) < 2: errors.append(f"{k}: варианты")
                if new and not 2 <= len(ids) <= 4: errors.append(f"{k}: у нового задания 2-4 варианта")
                if len({o["text"] for o in p["options"]}) != len(ids): errors.append(f"{k}: одинаковые тексты вариантов")
                if len(e["answer"]["correct"]) != 1 or e["answer"]["correct"][0] not in ids: errors.append(f"{k}: correct не из вариантов")
            elif typ in ("number_input","equation"):
                float(str(e["answer"]["value"]).replace(",", "."))
            elif typ == "fraction_input":
                if not re.fullmatch(r"\d+(\+\d+/\d+)?|\d+/\d+", str(e["answer"]["value"])): errors.append(f"{k}: формат дроби {e['answer']['value']}")
            elif typ == "categorize":
                bids = {b["id"] for b in p["buckets"]}; iid = {i["id"] for i in p["items"]}
                got = [x for v in e["answer"]["buckets"].values() for x in v]
                if set(e["answer"]["buckets"]) - bids or sorted(got) != sorted(iid): errors.append(f"{k}: categorize не сходится")
                if new and (not 2 <= len(bids) <= 3 or not 4 <= len(iid) <= 8): errors.append(f"{k}: categorize размер")
            elif typ == "matching":
                L = {x["id"] for x in p["left"]}; R = {x["id"] for x in p["right"]}
                pr = e["answer"]["pairs"]
                if set(pr) != L or set(pr.values()) != R: errors.append(f"{k}: matching не сходится")
            elif typ == "drag_order":
                ids = {i["id"] for i in p["items"]}
                if sorted(e["answer"]["order"]) != sorted(ids): errors.append(f"{k}: drag_order не сходится")
            elif typ == "step_by_step":
                if len(p["steps"]) != len(e["answer"]["steps"]) or (new and not 2 <= len(p["steps"]) <= 4): errors.append(f"{k}: steps")
                for a, b in zip(p["steps"], e["answer"]["steps"]):
                    if str(a["answer"]) != str(b["answer"]): errors.append(f"{k}: ответ шага расходится")
        except Exception as ex:
            errors.append(f"{k}: структура {typ}: {type(ex).__name__} {ex}")
            continue
        # чекер принимает ответ
        g = given_from_answer(e)
        if g is not None:
            try:
                r = check(typ, p, e["answer"], g)
                if not r.correct: errors.append(f"{k}: чекер не принимает записанный ответ")
            except Exception as ex:
                errors.append(f"{k}: чекер упал: {ex}")
        # подсказка 1 не раскрывает ответ
        if hs and (new or strict_all):
            for a in answer_texts(e):
                if typ in ("single_choice",) and len(a) > 25: continue
                if leaks(hs[0]["text"], a): errors.append(f"{k}: подсказка 1 содержит ответ «{a}»: {hs[0]['text']}")
        # разметка
        texts = [p.get("prompt", ""), p.get("explain", "")] + [h["text"] for h in hs]
        for t in texts:
            for m in ("**", "==", "++", "!!"):
                if t.count(m) % 2: errors.append(f"{k}: непарная разметка {m} в «{t[:50]}»")
        if subj in ("math", "ru") and not new and (not p.get("explain") or len(p["explain"]) < 15):
            errors.append(f"{k}: нет explain («Почему так?» пустое)")  # explain обязателен у ВСЕХ заданий математики и русского
        if subj == "math" and typ in ("number_input", "equation") and p.get("explain"):
            v = str(e["answer"].get("value", "")).replace(" ", "")
            if v and v not in p["explain"].replace(" ", "").replace("\u00a0", ""):
                errors.append(f"{k}: в explain нет числа ответа {v}")
        if new:
            if not p.get("explain") or len(p["explain"]) < 15: errors.append(f"{k}: нет explain")
            if not p.get("solution_steps"): errors.append(f"{k}: нет solution_steps")
        # математика: независимый пересчёт
        if subj == "math" and e.get("verify") and run_verify:
            try:
                comp = run_verify(e["verify"])
                if not _matches(comp, e): errors.append(f"{k}: verify={e['verify']} посчитано={comp} ответ={e['answer']}")
                verified += 1
            except Exception as ex:
                errors.append(f"{k}: verify упал: {type(ex).__name__} {ex}")
        elif subj == "math" and new:
            errors.append(f"{k}: у нового математического задания нет verify")
    # счётчики по навыкам
    table = collections.defaultdict(list)
    for (subj, sk), exs in by_skill.items():
        table[subj].append((len(exs), sk, len({x['type'] for x in exs})))
        if len(exs) < min_n: errors.append(f"навык {sk}: заданий {len(exs)} < {min_n}")
        if len({x['type'] for x in exs}) < 4: warns.append(f"навык {sk}: типов заданий {len({x['type'] for x in exs})} < 4")
    return errors, warns, table, verified, len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--min", type=int, default=15); ap.add_argument("--strict-all", action="store_true")
    ap.add_argument("--subjects", default="")
    a = ap.parse_args()
    errors, warns, table, verified, total = validate(a.min, a.strict_all)
    if a.subjects:
        keep = a.subjects.split(",")
        errors = [e for e in errors if not (e.startswith("навык ") and not any(f" {s}." in e for s in keep))]
    print(f"Всего заданий: {total}; математических с независимым пересчётом: {verified}")
    print(f"{'предмет':8}{'навыков':>8}{'заданий':>9}{'min':>5}{'avg':>7}")
    for s in ("math","ru","en","by","cim"):
        v = table.get(s)
        if v:
            n = [x[0] for x in v]; print(f"{s:8}{len(v):>8}{sum(n):>9}{min(n):>5}{sum(n)/len(n):>7.1f}")
    for w in warns[:20]: print("ПРЕДУПРЕЖДЕНИЕ:", w)
    print(f"Предупреждений: {len(warns)}")
    for e in errors: print("ОШИБКА:", e)
    print(f"Ошибок: {len(errors)}")
    sys.exit(1 if errors else 0)
