"""Помощники для генерации дополнительных тренировочных заданий (формат content_samples)."""
import ast, operator

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
        ast.Pow: operator.pow, ast.USub: operator.neg}


def calc(expr):
    def ev(n):
        if isinstance(n, ast.Expression): return ev(n.body)
        if isinstance(n, ast.Constant): return n.value
        if isinstance(n, ast.UnaryOp): return _BIN[type(n.op)](ev(n.operand))
        if isinstance(n, ast.BinOp): return _BIN[type(n.op)](ev(n.left), ev(n.right))
        raise ValueError(expr)
    return ev(ast.parse(expr, mode="eval"))


def num(v):
    if isinstance(v, float) and v == int(v): v = int(v)
    return str(v).replace(".", ",") if isinstance(v, float) else str(v)


def _hints(hints):
    return [{"level": i + 1, "text": t} for i, t in enumerate(hints)]


def _base(key, typ, diff, sec, payload, answer, hints, expl, verify=None):
    payload = dict(payload)
    payload["hints"] = _hints(hints)
    payload["explain"] = expl
    payload["solution_steps"] = [expl]
    e = {"key": key, "type": typ, "difficulty": diff, "est_seconds": sec, "payload": payload, "answer": answer}
    if verify: e["verify"] = verify
    return e


def nin(key, diff, sec, prompt, hints, expl, expr=None, value=None, typ="number_input", verify=None):
    """number_input / equation: ответ = вычисленное значение expr."""
    v = calc(expr) if expr is not None else value
    if isinstance(v, float) and v == int(v): v = int(v)
    ver = {"op": "eval", "expr": expr} if expr is not None else verify
    return _base(key, typ, diff, sec, {"prompt": prompt}, {"value": str(v).replace(".", ",") if isinstance(v, float) else str(v)}, hints, expl, ver)


def sc(key, diff, sec, prompt, options, correct, hints, expl, verify=None):
    """single_choice: correct — индекс верного варианта; verify по умолчанию literal."""
    ids = "abcd"
    opts = [{"id": ids[i], "text": t} for i, t in enumerate(options)]
    if verify is None: verify = {"op": "literal", "expected": options[correct]}
    return _base(key, "single_choice", diff, sec, {"prompt": prompt, "options": opts}, {"correct": [ids[correct]]}, hints, expl, verify)


def frac(key, diff, sec, prompt, hints, expl, value, verify, model=None, reduced=False):
    p = {"prompt": prompt}
    if model: p["model"] = model
    return _base(key, "fraction_input", diff, sec, p, {"value": value, "require_reduced": reduced}, hints, expl, verify)


def order(key, diff, sec, prompt, texts_in_correct_order, shuffle_idx, hints, expl, verify):
    """drag_order: показываем в перемешанном порядке; answer.order — id в верном порядке."""
    ids = "abcde"
    items = [{"id": ids[i], "text": texts_in_correct_order[j]} for i, j in enumerate(shuffle_idx)]
    pos = {texts_in_correct_order[j]: ids[i] for i, j in enumerate(shuffle_idx)}
    return _base(key, "drag_order", diff, sec, {"prompt": prompt, "items": items},
                 {"order": [pos[t] for t in texts_in_correct_order]}, hints, expl, verify)


def sbs(key, diff, sec, prompt, steps, hints, expl, verify):
    """steps: [(ask, expr)] — ответ шага считается."""
    st = [{"ask": a, "answer": calc(x) if isinstance(x, str) else x} for a, x in steps]
    st = [{"ask": s["ask"], "answer": int(s["answer"]) if isinstance(s["answer"], float) and s["answer"] == int(s["answer"]) else s["answer"]} for s in st]
    return _base(key, "step_by_step", diff, sec, {"prompt": prompt, "steps": st}, {"steps": [{"answer": s["answer"]} for s in st]}, hints, expl, verify)


def matching(key, diff, sec, prompt, pairs, hints, expl, shuffle_right=None):
    left = [{"id": f"l{i}", "text": a} for i, (a, b) in enumerate(pairs)]
    order_ = shuffle_right or list(range(len(pairs)))[::-1]
    right = [{"id": f"r{i}", "text": pairs[j][1]} for i, j in enumerate(order_)]
    rid = {j: f"r{i}" for i, j in enumerate(order_)}
    return _base(key, "matching", diff, sec, {"prompt": prompt, "left": left, "right": right},
                 {"pairs": {f"l{i}": rid[i] for i in range(len(pairs))}}, hints, expl, {"op": "pairs", "n": len(pairs)})


def categorize(key, diff, sec, prompt, buckets, items, hints, expl, verify=None):
    """buckets: [(id,title)], items: [(text, bucket_id)]"""
    its = [{"id": t, "text": t} for t, b in items]
    ans = {bid: [t for t, b in items if b == bid] for bid, _ in buckets}
    return _base(key, "categorize", diff, sec,
                 {"prompt": prompt, "buckets": [{"id": b, "title": t} for b, t in buckets], "items": its},
                 {"buckets": ans}, hints, expl, verify)


# ---------- помощники для языков и «Человека и мира» ----------
def K(skill, n): return f"{skill}.g{n:02d}"


def mc(skill, n, diff, prompt, correct, wrongs, hints, expl, sec=None):
    """single_choice: верный вариант ставим в позицию по номеру задания (чтобы ответы не стояли всегда первыми)."""
    opts = list(wrongs)
    pos = (n * 7 + len(correct)) % (len(opts) + 1)
    opts.insert(pos, correct)
    return sc(K(skill, n), diff, sec or (25 + 10 * diff), prompt, opts, pos, hints, expl, verify=None)


def numq(skill, n, diff, prompt, value, hints, expl, sec=None):
    return _base(K(skill, n), "number_input", diff, sec or (30 + 10 * diff), {"prompt": prompt}, {"value": str(value)}, hints, expl)


def punct(skill, n, diff, words, commas, hints, expl, prompt="Поставь запятые: нажми на место между словами"):
    return _base(K(skill, n), "punctuation", diff, 45, {"prompt": prompt, "words": words}, {"commas": commas}, hints, expl)


def dicta(skill, n, diff, text, hints, expl, lang="ru-RU", prompt="Послушай и запиши"):
    return _base(K(skill, n), "dictation", diff, 60, {"prompt": prompt, "say": text, "lang": lang}, {"value": text}, hints, expl)


def fill(skill, n, diff, left, right, opts, correct, hints, expl, prompt="Найди потерянную букву"):
    return _base(K(skill, n), "fill_letters", diff, 25, {"prompt": prompt, "parts": [left, right], "options": [{"id": o, "text": o} for o in opts]},
                 {"correct": [correct]}, hints, expl)


def cat(skill, n, diff, prompt, buckets, items, hints, expl):
    return categorize(K(skill, n), diff, 60, prompt, buckets, items, hints, expl, None)


def mat(skill, n, diff, prompt, pairs, hints, expl):
    return matching(K(skill, n), diff, 60, prompt, pairs, hints, expl)


def drag(skill, n, diff, prompt, texts, shuffle, hints, expl):
    return order(K(skill, n), diff, 50, prompt, texts, shuffle, hints, expl, None)
