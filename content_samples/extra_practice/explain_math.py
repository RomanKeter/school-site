"""Генерация детских пояснений («Почему так?») для старых заданий по математике.
Пояснение строится из конкретных чисел задания (verify/answer) и уже написанных подсказок. Запуск: python explain_math.py"""
import json, re, sys
from fractions import Fraction
from math import gcd
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent.parent
MATH_FILES = ["math_divisibility.json", "math_fractions.json", "math_naturals.json", "math_divisibility_more.json",
              "math_expressions.json", "math_fractions_more.json", "math_fractions_q3.json", "math_geometry.json"]


def fmt(n):
    if isinstance(n, float) and n == int(n): n = int(n)
    return f"{n:,}".replace(",", " ") if isinstance(n, int) and abs(n) >= 10000 else str(n)


def pretty(expr):
    s = expr.replace("**2", "²").replace("**3", "³").replace("**4", "⁴").replace("**", "^")
    s = s.replace("*", " · ").replace("/", " : ").replace("//", " : ")
    s = re.sub(r"(?<=[\d)²³⁴])\s*\+\s*", " + ", s)
    s = re.sub(r"(?<=[\d)²³⁴])\s*-\s*", " − ", s)
    return re.sub(r"\s+", " ", s).strip()


def pf(s):
    s = str(s).replace(" ", "")
    if "+" in s:
        w, r = s.split("+", 1); return int(w) + Fraction(r)
    return Fraction(s)


def divisors(n): return [d for d in range(1, n + 1) if n % d == 0]


def digits_sum_txt(n):
    ds = [int(c) for c in str(abs(n))]
    return " + ".join(map(str, ds)), sum(ds)


def div_text(n, d):
    ok = n % d == 0
    N = fmt(n)
    if d == 2: t = f"Последняя цифра числа {N} — {abs(n) % 10}, " + ("она чётная" if ok else "она нечётная") + f", поэтому {N} " + ("делится" if ok else "не делится") + " на 2."
    elif d == 5: t = f"Последняя цифра числа {N} — {abs(n) % 10}. " + ("Это 0 или 5" if ok else "Это не 0 и не 5") + f", поэтому {N} " + ("делится" if ok else "не делится") + " на 5."
    elif d == 10: t = f"Последняя цифра числа {N} — {abs(n) % 10}. " + ("Ноль на конце" if ok else "Нет нуля на конце") + f", поэтому {N} " + ("делится" if ok else "не делится") + " на 10."
    elif d in (3, 9):
        a, sm = digits_sum_txt(n)
        t = f"Сумма цифр числа {N}: {a} = {sm}. " + (f"{sm} делится на {d}" if sm % d == 0 else f"{sm} не делится на {d}") + f", значит {N} " + ("делится" if ok else "не делится") + f" на {d}."
    elif d == 4:
        t = f"Берём две последние цифры: {abs(n) % 100:02d}. " + (f"{abs(n) % 100} делится на 4" if abs(n) % 100 % 4 == 0 else f"{abs(n) % 100} не делится на 4") + f", поэтому {N} " + ("делится" if ok else "не делится") + " на 4."
    elif d == 6:
        _, sm = digits_sum_txt(n)
        t = f"Для делимости на 6 нужно, чтобы число делилось и на 2, и на 3. У {N} последняя цифра {abs(n) % 10} ({'чётная' if n % 2 == 0 else 'нечётная'}), сумма цифр {sm} ({'делится' if sm % 3 == 0 else 'не делится'} на 3). Значит, {N} " + ("делится" if ok else "не делится") + " на 6."
    else:
        t = f"Делим: {N} : {d} " + ("делится нацело" if ok else f"даёт остаток {n % d}") + "."
    return t


def last_hint(e):
    hs = e["payload"].get("hints", [])
    return hs[-1]["text"] if hs else ""


def ans_text(e):
    a = e["answer"]; p = e["payload"]
    if "correct" in a:
        o = {x["id"]: x["text"] for x in p.get("options", [])}
        return "; ".join(o[i] for i in a["correct"])
    if "value" in a: return str(a["value"])
    return ""


def tail(e):
    hs = [h["text"].strip() for h in e["payload"].get("hints", []) if h["text"].strip() and not h["text"].strip().endswith("?")]
    return (" " + " ".join(hs[-2:])) if hs else ""


def prompt_based(e):
    """Разбор по тексту вопроса, когда у задания нет verify (числа берём из условия)."""
    p, t, a = e["payload"], e["type"], e["answer"]
    q = p.get("prompt", ""); at = ans_text(e)
    q2 = q.replace("−", "-").replace("×", "*").replace("·", "*").replace("÷", ":")
    m = re.search(r"(\d+)/(\d+)\s*\?\s*(\d+)/(\d+)", q2)
    if m and t == "single_choice":
        v = {"a": f"{m[1]}/{m[2]}", "b": f"{m[3]}/{m[4]}"}
        A, B = pf(v["a"]), pf(v["b"]); rel = ">" if A > B else "<" if A < B else "="
        if A.denominator == B.denominator:
            return f"У дробей одинаковые знаменатели ({m[2]}), поэтому сравниваем числители: {m[1]} и {m[3]}. {m[1]} {'>' if int(m[1])>int(m[3]) else '<' if int(m[1])<int(m[3]) else '='} {m[3]}, значит {v['a']} {rel} {v['b']}. Верный ответ: **{at}**."
        if A.numerator == B.numerator:
            return f"Числители одинаковые ({m[1]}), а знаменатели разные: {m[2]} и {m[4]}. Чем больше частей, тем они мельче, поэтому {v['a']} {rel} {v['b']}. Верный ответ: **{at}**."
        D = A.denominator * B.denominator // gcd(A.denominator, B.denominator)
        return f"Общий знаменатель {D}: {v['a']} = {A.numerator*(D//A.denominator)}/{D}, {v['b']} = {B.numerator*(D//B.denominator)}/{D}. Значит, {v['a']} {rel} {v['b']}. Верный ответ: **{at}**."
    m = re.search(r"(Сложи|Вычти|Реши|Вычисли)[^:]*:\s*(\d+)/(\d+)\s*([+\-])\s*(\d+)/(\d+)(?:\s*([+\-])\s*(\d+)/(\d+))?\s*$", q2.strip())
    if m and t == "fraction_input":
        den = int(m[3]); ns = [int(m[2]), int(m[5])] + ([int(m[8])] if m[8] else [])
        sg = [m[4]] + ([m[7]] if m[7] else [])
        res = ns[0]
        expr = str(ns[0])
        for s_, n_ in zip(sg, ns[1:]):
            res = res + n_ if s_ == "+" else res - n_
            expr += f" {s_.replace('-', '−')} {n_}"
        return f"У всех дробей знаменатель {den}, он остаётся прежним. Действуем с числителями: {expr} = {res}. Получаем **{res}/{den}**" + (f", это можно записать и как {a['value']}." if a.get('value') and a['value'] != f"{res}/{den}" else ".")
    m = re.search(r"Найди x:\s*x\s*([+\-])\s*(\d+)/(\d+)\s*=\s*(\d+)/(\d+)", q2)
    if m:
        s_ = m[1]; n1, n2, d = int(m[2]), int(m[4]), int(m[3])
        return f"Знаменатель {d} у всех дробей один. " + (f"x = {n2}/{d} − {n1}/{d} = {n2-n1}/{d}." if s_ == "+" else f"x = {n2}/{d} + {n1}/{d} = {n1+n2}/{d}.") + f" Ответ: **{a['value']}**."
    mod = p.get("model")
    if mod and mod.get("kind") == "strip" and t == "fraction_input":
        k = sum(mod["parts"]) if isinstance(mod["parts"], list) and mod["parts"] and isinstance(mod["parts"][0], int) and len(mod["parts"]) > 0 and False else len(mod["parts"])
        return f"Полоска разделена на {mod['n']} равных частей, закрашено {k}. Закрашенная часть — **{k}/{mod['n']}**: сверху число закрашенных частей, снизу — сколько всего частей."
    m = re.search(r"НОД\((\d+),\s*(\d+)\)", q)
    if m and t == "number_input":
        A, B = int(m[1]), int(m[2]); g = gcd(A, B)
        com = [d for d in divisors(A) if B % d == 0]
        return f"Делители {A}: {', '.join(map(str, divisors(A)))}. Делители {B}: {', '.join(map(str, divisors(B)))}. Общие: {', '.join(map(str, com))}. Наибольший — **{g}**."
    m = re.search(r"Сколько чисел от (\d+) до (\d+) делятся на (\d+)", q)
    if m:
        lo, hi, d = map(int, m.groups()); ms = [x for x in range(lo, hi + 1) if x % d == 0]
        return f"Числа от {lo} до {hi}, которые делятся на {d}: {', '.join(map(str, ms))}. Их **{len(ms)}**."
    m = re.search(r"Сумма цифр числа ([\d ]+)", q)
    if m and t == "number_input":
        n = int(m[1].replace(" ", "")); s_, sm = digits_sum_txt(n)
        return f"Складываем цифры числа {fmt(n)}: {s_} = **{sm}**."
    if "простых чисел от 1 до 20" in q:
        pr = [x for x in range(2, 21) if all(x % d for d in range(2, x))]
        return f"Простые числа до 20: {', '.join(map(str, pr))}. Их **{len(pr)}** (число 1 не простое и не составное)."
    m = re.search(r"вместо \*, чтобы (\d)\*(\d) делилось на (\d+)", q)
    if m:
        x, y, d = int(m[1]), int(m[2]), int(m[3]); c = int(at)
        return f"Сумма цифр числа {x}*{y} равна {x} + * + {y} = {x+y} + *. Если * = {c}, получаем {x+y+c}, а {x+y+c} делится на {d}. Верный ответ: **{c}**."
    m = re.search(r"Какое (?:из чисел |число )?делится на (\d+)\?", q)
    if m and t == "single_choice":
        d = int(m[1]); o = {x["id"]: x["text"] for x in p["options"]}
        nums = {k: int(v.replace(" ", "")) for k, v in o.items() if v.replace(" ", "").isdigit()}
        if len(nums) == len(o):
            want = nums[a["correct"][0]]; other = [v for k, v in nums.items() if k != a["correct"][0]][0]
            return f"{div_text(want, d)} Значит, подходит **{fmt(want)}**. Для сравнения: {div_text(other, d)}"
    m = re.search(r"Реши уравнение:\s*(.+)$", q2)
    if m and t == "equation":
        eq = m[1].strip().rstrip(".")
        lhs, rhs = eq.split("=")
        x = a["value"]
        py = lambda s_: s_.replace("x", f"({x})").replace(":", "/").replace("×", "*")
        try:
            chk = f"{lhs.strip()} = {rhs.strip()}"
            ok = abs(eval(py(lhs)) - eval(py(rhs))) < 1e-9
        except Exception:
            ok = None
        steps = ""
        if re.fullmatch(r"x \+ (\d+)", lhs.strip()): c = int(re.findall(r"\d+", lhs)[0]); steps = f"x = {rhs.strip()} − {c} = {x}."
        elif re.fullmatch(r"x - (\d+)", lhs.strip()): c = int(re.findall(r"\d+", lhs)[0]); steps = f"x = {rhs.strip()} + {c} = {x}."
        elif re.fullmatch(r"(\d+) \* x", lhs.strip()): c = int(re.findall(r"\d+", lhs)[0]); steps = f"x = {rhs.strip()} : {c} = {x}."
        elif re.fullmatch(r"(\d+) : x", lhs.strip()): c = int(re.findall(r"\d+", lhs)[0]); steps = f"x = {c} : {rhs.strip()} = {x}."
        elif re.fullmatch(r"(\d+) \* x \+ (\d+)", lhs.strip()):
            c, b_ = map(int, re.findall(r"\d+", lhs)); steps = f"Сначала {c} · x = {rhs.strip()} − {b_} = {int(rhs)-b_}, потом x = {int(rhs)-b_} : {c} = {x}."
        if steps:
            return f"{steps} Проверка: " + lhs.strip().replace("x", str(x)).replace("*", "·").replace("-", "−") + f" = {rhs.strip()} ✓. Ответ: **{x}**."
    m = re.search(r"делится на (\d+) или нет", q)
    if m and t == "categorize":
        d = int(m[1]); yes = a["buckets"]["yes"]; no = a["buckets"]["no"]
        def one(x):
            n = int(x)
            if d in (3, 9): return f"{n} (сумма цифр {digits_sum_txt(n)[1]})"
            return f"{n} (оканчивается на {n % 10})"
        rule = {5: "число делится на 5, если оканчивается на 0 или 5", 3: "число делится на 3, если сумма его цифр делится на 3", 9: "число делится на 9, если сумма его цифр делится на 9", 2: "число делится на 2, если оно оканчивается чётной цифрой", 10: "число делится на 10, если оно оканчивается на 0"}.get(d, "проверяем делением")
        return f"Правило: {rule}. Делятся на {d}: {', '.join(one(x) for x in yes)}. Не делятся: {', '.join(one(x) for x in no)}."
    if t == "categorize" and set(a["buckets"]) == {"prime", "comp"}:
        def fac(n):
            fs, k = [], 2
            while n > 1:
                while n % k == 0: fs.append(k); n //= k
                k += 1
            return " · ".join(map(str, fs))
        return "Простое число делится только на 1 и на себя. Простые: " + ", ".join(a["buckets"]["prime"]) + ". Составные: " + ", ".join(f"{x} = {fac(int(x))}" for x in a["buckets"]["comp"]) + "."
    key = (q.strip(), at if t == "single_choice" else "")
    OV = {
        ("Какое число делится и на 2, и на 5?", "60"): "Число, которое делится и на 2, и на 5, оканчивается на 0 (чётное и с 5 вместе). Из вариантов 25, 34, 60, 75 нуль на конце только у **60**: 60 : 2 = 30 и 60 : 5 = 12.",
        ("Какое самое маленькое трёхзначное число делится на 10?", ""): "Самое маленькое трёхзначное число — 100. Оно оканчивается нулём, значит делится на 10: 100 : 10 = 10. Ответ: **100**.",
        ("Чему равна сумма цифр числа 6 471?", ""): "Складываем цифры числа 6 471 по очереди: 6 + 4 = 10, 10 + 7 = 17, 17 + 1 = 18. Ответ: **18**.",
        ("Число делится на 9. Делится ли оно на 3?", "Да, всегда"): "9 = 3 · 3. Если число делится на 9, то его можно разделить на 3, а потом ещё раз на 3. Например, 27 : 9 = 3 и 27 : 3 = 9. Значит, ответ: **Да, всегда**.",
        ("Какое число простое?", "13"): "У простого числа ровно два делителя: 1 и оно само. 4 = 2 · 2, 6 = 2 · 3, 15 = 3 · 5 — составные, а у 13 делителей только 1 и 13. Ответ: **13**.",
        ("Сколько делителей у простого числа?", "2"): "Простое число делится только на 1 и на само себя, например у 7 делители 1 и 7. Это ровно **2** делителя.",
        ("Какое единственное чётное простое число?", "2"): "Чётные числа делятся на 2, поэтому у каждого чётного числа, кроме 2, есть третий делитель — 2. У самого числа 2 делители только 1 и 2, так что оно простое: **2**.",
        ("Пиццу разрезали на 8 кусков, съели 3. Какую часть съели?", "3/8"): "Всего кусков 8 — это знаменатель, съели 3 — это числитель. Съели **3/8** пиццы.",
        ("Какая дробь меньше единицы?", "4/9"): "Дробь меньше единицы, когда числитель меньше знаменателя: 4 < 9, поэтому 4/9 < 1. У 7/7 числитель равен знаменателю (это 1), а у 9/5 и 10/3 числитель больше знаменателя. Ответ: **4/9**.",
        ("Какая дробь больше?", "9/11"): "У всех дробей знаменатель 11, поэтому больше та, у которой больше числитель. Числители: 2, 9, 5, 1. Наибольший — 9, значит больше всех **9/11**.",
        ("Сколько будет 4/9 − 1/9?", "3/9"): "Знаменатели одинаковые (9), поэтому вычитаем числители: 4 − 1 = 3, а знаменатель остаётся 9. Получается **3/9**.",
        ("Раздели дроби", ""): "",
    }
    if key in OV and OV[key]: return OV[key]
    if q.startswith("Найди НОД(42, 56)"): return "Оба числа делятся на 7: 42 : 7 = 6 и 56 : 7 = 8. У 6 и 8 есть ещё общий делитель 2, значит общий делитель всего 7 · 2 = 14. НОД(42, 56) = **14**."
    if q.startswith("Разложи 60 на простые"): return "Делим 60 на самое маленькое простое число, пока делится: 60 : 2 = 30, 30 : 2 = 15, 15 : 3 = 5. Остаётся простое число 5. Значит, 60 = 2 · 2 · 3 · 5."
    if q.startswith("Расставь дроби от меньшей к большей") and t == "drag_order":
        it = {x["id"]: x["text"] for x in p["items"]}
        return "У дробей одинаковый знаменатель 12, поэтому сравниваем числители: " + " < ".join(it[i].split("/")[0] for i in a["order"]) + ". Порядок дробей: " + " → ".join(it[i] for i in a["order"]) + "."
    if q.startswith("Маша прочитала 2/9"): return "За два дня Маша прочитала 2/9 + 4/9 = 6/9. Вся книга — это 9/9, поэтому осталось 9/9 − 6/9 = 3/9. Числитель ответа: **3**."
    if q.startswith("Велосипедист ехал 3 ч"): return "Путь = скорость · время. За первые 3 часа: 12 · 3 = 36 км. За следующие 2 часа: 15 · 2 = 30 км. Весь путь: 36 + 30 = **66** км."
    if q.startswith("Расставь действия по порядку: 48"): return "Сначала выполняем скобки: 6 + 2 = 8. Потом слева направо умножение и деление: 48 : 8 = 6, затем 6 · 3 = 18. В конце вычитание: 18 − 5 = 13."
    if q.startswith("Соедини дробь и её название"):
        L = {x["id"]: x["text"] for x in p["left"]}; R = {x["id"]: x["text"] for x in p["right"]}
        return "Верные пары: " + "; ".join(f"{L[k]} — {R[r]}" for k, r in a["pairs"].items()) + ". Читаем дробь так: сначала числитель, потом знаменатель."
    return None


def explain_for(e):
    t, v, a, p = e["type"], e.get("verify"), e["answer"], e["payload"]
    op = v["op"] if v else None
    at = ans_text(e)
    if not v:
        r = prompt_based(e)
        if r: return r
    if op == "divisible_bool":
        txt = div_text(v["n"], v["d"])
        return txt
    if op in ("divisible_which", "not_divisible_which"):
        d = v["d"]; opts = v["options"]
        want = [x for x in opts if (x % d == 0) == (op == "divisible_which")][0]
        other = [x for x in opts if x != want][0]
        return f"Проверяем признак делимости на {d}. {div_text(want, d)} Значит, подходит число **{fmt(want)}**. Для сравнения: {div_text(other, d)}"
    if op == "categorize_div":
        d = v["d"]
        yes = [fmt(x) for x in v["items"] if x % d == 0]; no = [fmt(x) for x in v["items"] if x % d]
        return f"Проверяем каждое число на делимость на {d}. Делятся: {', '.join(yes) or 'ни одно'}. Не делятся: {', '.join(no) or 'ни одно'}."
    if op == "gcd" and t == "number_input":
        A, B = v["a"], v["b"]; g = gcd(A, B)
        common = [d for d in divisors(A) if B % d == 0]
        return f"Делители {A}: {', '.join(map(str, divisors(A)))}. Делители {B}: {', '.join(map(str, divisors(B)))}. Общие: {', '.join(map(str, common))}. Наибольший из них — **{g}**, это НОД({A}, {B})."
    if op == "lcm" and t == "number_input":
        A, B = v["a"], v["b"]; big, small = max(A, B), min(A, B)
        k = 1
        mult = []
        while True:
            m = big * k; mult.append(m)
            if m % small == 0: break
            k += 1
        return f"Выписываем кратные числа {big}: {', '.join(map(str, mult))}. Первое из них делится на {small} — это **{mult[-1]}**, значит НОК({A}, {B}) = {mult[-1]}."
    if op in ("mod", "floordiv") and t == "number_input":
        A, B = v["a"], v["b"]; q, r = divmod(A, B)
        return f"{A} : {B}: число {B} можно взять {q} раз, потому что {B} · {q} = {B*q} — это не больше {A}, а {B} · {q+1} = {B*(q+1)} уже больше. Остаток: {A} − {B*q} = {r}. " + ("Ответ — остаток **%d**." % r if op == "mod" else "Неполное частное — **%d**." % q)
    if op == "round" and t == "number_input":
        n, pl = v["n"], v["place"]
        name = {10: "десятков", 100: "сотен", 1000: "тысяч", 10000: "десятков тысяч"}.get(pl, str(pl))
        r = n % pl; up = r >= pl // 2
        return f"Округляем {fmt(n)} до {name}. Смотрим на цифру справа от этого разряда: " + (f"справа остаётся {r}, это не меньше {pl//2}, поэтому разряд увеличиваем на 1." if up else f"справа остаётся {r}, это меньше {pl//2}, поэтому разряд оставляем.") + f" Получается **{fmt(int(a['value']))}**."
    if op == "mean" and t == "number_input":
        xs = v["args"]; s = sum(xs)
        return f"Среднее арифметическое = сумма : количество. Сумма: {' + '.join(map(str, xs))} = {s}. Чисел {len(xs)}, поэтому {s} : {len(xs)} = **{s // len(xs)}**."
    if op == "count_div":
        ms = [x for x in range(v["a"], v["b"] + 1) if x % v["d"] == 0]
        return f"Выписываем числа от {v['a']} до {v['b']}, которые делятся на {v['d']}: {', '.join(map(str, ms))}. Их **{len(ms)}**."
    if op == "digit_sum":
        s_, sm = digits_sum_txt(v["n"])
        return f"Складываем все цифры числа {fmt(v['n'])}: {s_} = **{sm}**."
    if op == "eval" and t in ("number_input", "equation", "step_by_step"):
        ex = v["expr"]
        val = a.get("value")
        if re.fullmatch(r"\s*-?[\d.]+\s*", ex):
            r = f"Ответ: **{val if val is not None else ex}**." if t != "step_by_step" else ""
            if t == "step_by_step": r = "Идём по шагам: " + "; ".join(f"{s['ask']} → {s['answer']}" for s in p["steps"]) + "."
            return (r + tail(e)).strip()
        if t == "step_by_step":
            return "Идём по шагам: " + "; ".join(f"{s['ask']} → {s['answer']}" for s in p["steps"]) + f". Всё вместе: {pretty(ex)} = **{p['steps'][-1]['answer']}**."
        if t == "equation": return f"Находим неизвестное: {pretty(ex)} = **{val}**. Можно проверить, подставив найденное число в уравнение."
        return f"Считаем по порядку действий: {pretty(ex)} = **{val}**."
    if op == "frac_binop":
        sym = {"add": "+", "sub": "−", "mul": "·", "div": ":"}[v["binop"]]
        res = pf(v["a"]) .__class__(0)
        A, B = pf(v["a"]), pf(v["b"])
        R = {"add": A + B, "sub": A - B, "mul": A * B, "div": A / B}[v["binop"]]
        shown = a.get("value") if "value" in a else str(R)
        extra = ""
        if v["binop"] in ("add", "sub") and A.denominator != B.denominator:
            D = A.denominator * B.denominator // gcd(A.denominator, B.denominator)
            extra = f" Приводим к общему знаменателю {D}: {A.numerator * (D // A.denominator)}/{D} и {B.numerator * (D // B.denominator)}/{D}."
        elif v["binop"] in ("add", "sub"):
            extra = " Знаменатель остаётся тем же, действия делаем с числителями."
        elif v["binop"] == "mul":
            extra = " Умножаем числитель на числитель и знаменатель на знаменатель, потом сокращаем."
        else:
            extra = " Деление заменяем умножением на обратную дробь."
        def sh(x):
            x = str(x)
            if "+" in x: w, r = x.split("+", 1); return f"({w} {r})"
            return x
        shown = str(shown); shown = shown.replace("+", " ") if "+" in shown else shown
        return f"Считаем: {sh(v['a'])} {sym} {sh(v['b'])} = **{shown}**.{extra}"
    if op == "frac_cmp" and t == "single_choice":
        A, B = pf(v["a"]), pf(v["b"]); rel = v["rel"]
        D = A.denominator * B.denominator // gcd(A.denominator, B.denominator)
        x, y = A.numerator * (D // A.denominator), B.numerator * (D // B.denominator)
        word = {">": "больше", "<": "меньше", "=": "равна", "!=": "не равна"}[rel]
        return f"Приводим дроби к общему знаменателю {D}: {v['a']} = {x}/{D}, {v['b']} = {y}/{D}. Сравниваем числители {x} и {y}: {v['a']} {word} {v['b']}. Верный ответ: **{at}**."
    if op == "frac_reduce":
        A = pf(v["value"]); g = gcd(*(int(x) for x in v["value"].split("/")))
        n_, d_ = (int(x) for x in v["value"].split("/"))
        return f"Находим общий делитель числителя и знаменателя: {n_} и {d_} делятся на {g}. {n_} : {g} = {n_//g}, {d_} : {g} = {d_//g}. Получаем **{A.numerator}/{A.denominator}**."
    if op == "pairs" or t == "matching":
        L = {x["id"]: x["text"] for x in p["left"]}; R = {x["id"]: x["text"] for x in p["right"]}
        return "Верные пары: " + "; ".join(f"{L[k]} — {R[r]}" for k, r in a["pairs"].items()) + "."
    if t == "drag_order":
        it = {x["id"]: x["text"] for x in p["items"]}
        return "Правильный порядок: " + " → ".join(it[i] for i in a["order"]) + "." + tail(e)
    if t == "categorize":
        bt = {b["id"]: b["title"] for b in p["buckets"]}
        return "Получилось так: " + "; ".join(f"{bt[b]}: {', '.join(ids)}" for b, ids in a["buckets"].items()) + "." + tail(e)
    if t == "step_by_step":
        return "Идём по шагам: " + "; ".join(f"{s['ask']} → {s['answer']}" for s in p["steps"]) + "." + tail(e)
    if t == "single_choice":
        return f"Верный ответ: **{at}**.{tail(e)}"
    if t in ("number_input", "equation", "fraction_input"):
        return f"Ответ: **{at}**.{tail(e)}"
    return f"Верный ответ: **{at}**.{tail(e)}"


def main():
    n = 0; total = 0
    for f in MATH_FILES:
        d = json.loads((SAMPLES / f).read_text(encoding="utf-8"))
        ch = False
        for t in d["topics"]:
            for s in t["skills"]:
                for e in s["exercises"]:
                    total += 1
                    if e["payload"].get("explain"): continue
                    e["payload"]["explain"] = explain_for(e); n += 1; ch = True
        if ch: (SAMPLES / f).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("explain добавлено:", n, "из", total)


if __name__ == "__main__":
    main()
