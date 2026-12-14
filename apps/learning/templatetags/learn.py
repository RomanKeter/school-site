import random
import re

from django import template
from django.utils.html import escape, format_html, mark_safe

register = template.Library()

SHADES = ["#2F6FDB", "#E8A317", "#7A4FD6"]


@register.filter
def shuffled(seq):
    """FR-LRN-7: порядок вариантов перемешивается при каждом показе."""
    items = list(seq or [])
    random.shuffle(items)
    return items


@register.simple_tag
def visual_model(model):
    """Визуальные модели 11.9: полоска дроби, столбчатая модель, весы."""
    if not model:
        return ""
    kind = model.get("kind")
    if kind == "strip":
        n = int(model.get("n", 1))
        parts = [int(p) for p in model.get("parts", [])]
        w, h = 560, 64
        cw = w / n
        cells = []
        idx = 0
        colors = []
        for pi, cnt in enumerate(parts):
            colors += [SHADES[pi % len(SHADES)]] * cnt
        for i in range(n):
            fill = colors[i] if i < len(colors) else "#FFFFFF"
            cells.append(
                f'<rect x="{i * cw + 2:.1f}" y="2" width="{cw - 4:.1f}" height="{h - 4}" rx="8" '
                f'fill="{fill}" stroke="#2B2B33" stroke-width="2"/>'
            )
            idx += 1
        label = f"Полоска из {n} равных частей" + (f", закрашено: {' и '.join(map(str, parts))}" if parts else "")
        return mark_safe(
            f'<svg class="vmodel" viewBox="0 0 {w} {h}" role="img" aria-label="{label}">{"".join(cells)}</svg>'
        )
    if kind == "bar":
        segs = model.get("segments", [])
        w = 560
        sw = w / max(1, len(segs))
        out = []
        for i, s in enumerate(segs):
            lbl = s.get("label", "")
            unknown = "?" in lbl
            stroke = "#E8A317" if unknown else "#2F6FDB"
            out.append(
                f'<rect x="{i * sw + 2:.0f}" y="6" width="{sw - 4:.0f}" height="52" rx="8" fill="#E6EFFD" '
                f'stroke="{stroke}" stroke-width="3"/>'
                f'<text x="{i * sw + sw / 2:.0f}" y="38" text-anchor="middle" font-size="18" font-weight="700" fill="#2B2B33">{lbl}</text>'
            )
        return mark_safe(f'<svg class="vmodel" viewBox="0 0 {w} 64" role="img" aria-label="Столбчатая модель">{"".join(out)}</svg>')
    if kind == "scales":
        from django.templatetags.static import static
        return format_html('<img class="vmodel" style="max-width:220px" src="{}" alt="Весы">', static("img/scales.svg"))
    return ""


@register.filter
def get_item(d, key):
    try:
        return d.get(key)
    except AttributeError:
        return None


@register.simple_tag
def tiles_for(word, extra=2):
    letters = list(word.lower().replace(" ", ""))
    pool = "abcdeghiklmnoprstuw"
    for _ in range(extra):
        letters.append(random.choice([c for c in pool if c not in letters] or pool))
    random.shuffle(letters)
    return letters


# ---------- Цветовая разметка текста (rich_text / plain_text) ----------
_TAG_SPLIT = re.compile(r"(</?(?:span|strong)\b[^>]*>)", re.I)

_EXPLICIT = [
    (re.compile(r"==(.+?)=="), r'<span class="hl-rule">\1</span>'),
    (re.compile(r"\+\+(.+?)\+\+"), r'<span class="hl-good">\1</span>'),
    (re.compile(r"!!(.+?)!!"), r'<span class="hl-warn">\1</span>'),
    (re.compile(r"\*\*(.+?)\*\*"), r'<strong class="hl-emph">\1</strong>'),
]

_FRAC = r"\d+\s*/\s*\d+"
_OPS = r"\s*[=+\u2212\u00d7\u00b7:]\s*"
_RE_EXPR = re.compile(rf"(?<![\d/])((?:{_FRAC})(?:{_OPS}{_FRAC})+)(?![\d/])")
_RE_FRAC = re.compile(rf"(?<![\d/])({_FRAC})(?![\d/])")
_RE_BLANK_RUN = re.compile(r"_{3,}")
_RE_BLANK_IN_WORD = re.compile(r"(?<=[\w«»„“\"])_(?=[\w«»„“\"»])")
_RE_ANSWER = re.compile(r"(^|[.!?…]\s+|;\s+)Ответ:\s*(.+?)(?=\s*[.!?…](?:\s|$)|$)", re.M)
_RE_WARN = re.compile(
    r"(^|[.!?…]\s+|;\s+)(Исключения|Исключение|Ловушка|Внимание):\s*(.+?)(?=\s*[.!?…](?:\s|$)|$)",
    re.M,
)
_ACTION_START = re.compile(
    r"^(Вставь|Выбери|Найди|Реши|Посчитай|Запиши|Впиши|Укажи|Определи|Вычисли|"
    r"Сложи|Вычти|Умножь|Раздели|Прочитай|Переведи|Дополни|Исправь|Расставь|"
    r"Подбери|Соедини|Отметь|Сравни|Введи|Напиши|Посмотри|Проверь|"
    r"Fill|Choose|Find|Write|Complete|Select|Read|Translate|Solve|Calculate)\b",
    re.I,
)


def _map_text_nodes(html, fn):
    """Применить fn только к тексту вне <span> / <strong> (без двойного оборачивания)."""
    depth = 0
    out = []
    for part in _TAG_SPLIT.split(html):
        if part.lower().startswith("</") and part.endswith(">"):
            depth = max(0, depth - 1)
            out.append(part)
        elif part.startswith("<") and part.endswith(">"):
            depth += 1
            out.append(part)
        else:
            out.append(fn(part) if depth == 0 and part else part)
    return "".join(out)


def _rich_text_html(value: str) -> str:
    html = escape(str(value))
    for rx, repl in _EXPLICIT:
        html = _map_text_nodes(html, lambda t, rx=rx, repl=repl: rx.sub(repl, t))

    def markers(t):
        t = _RE_ANSWER.sub(
            lambda m: f'{m.group(1)}Ответ: <span class="hl-good">{m.group(2).strip()}</span>',
            t,
        )
        t = _RE_WARN.sub(
            lambda m: f'{m.group(1)}<span class="hl-warn">{m.group(2)}: {m.group(3).strip()}</span>',
            t,
        )
        return t

    html = _map_text_nodes(html, markers)
    html = _map_text_nodes(html, lambda t: _RE_EXPR.sub(r'<span class="hl-rule">\1</span>', t))
    html = _map_text_nodes(html, lambda t: _RE_FRAC.sub(r'<span class="hl-rule">\1</span>', t))
    html = _map_text_nodes(html, lambda t: _RE_BLANK_RUN.sub('<span class="hl-blank">?</span>', t))
    html = _map_text_nodes(html, lambda t: _RE_BLANK_IN_WORD.sub('<span class="hl-blank">?</span>', t))
    return _wrap_rt_lines(html)


def _wrap_rt_lines(html: str) -> str:
    """Многострочный текст — каждая непустая строка в <span class="rt-line"> (блок)."""
    if "\n" not in html and "\r" not in html:
        return html
    parts = []
    for line in html.splitlines():
        if line.strip():
            parts.append(f'<span class="rt-line">{line}</span>')
    return "".join(parts)


@register.filter(is_safe=True)
def rich_text(value):
    """Экранирует HTML, затем расставляет смысловую цветовую разметку и переносы строк."""
    if value is None or value == "":
        return ""
    return mark_safe(_rich_text_html(value))


@register.filter
def plain_text(value):
    """Убирает теги == ++ !! ** — для data-speak и обычного текста."""
    if value is None:
        return ""
    s = str(value)
    for rx, _repl in _EXPLICIT:
        s = rx.sub(r"\1", s)
    return s


@register.filter
def split_prompt(value):
    """Разделить prompt на короткую инструкцию и условие, если это однозначно."""
    text = str(value or "").strip()
    if not text:
        return {"action": "", "condition": ""}
    if "\n" in text:
        first, rest = text.split("\n", 1)
        if first.strip() and rest.strip():
            return {"action": first.strip(), "condition": rest.strip()}
    m = re.match(r"^(.+?[.!?])\s+(.+)$", text, re.S)
    if m and _ACTION_START.match(m.group(1)) and len(m.group(1)) <= 140:
        return {"action": m.group(1).strip(), "condition": m.group(2).strip()}
    return {"action": "", "condition": text}


@register.filter
def terms(value):
    """Ссылки терминов (ТЗ): слова из словарика в объяснениях и подсказках становятся неприметными ссылками."""
    from apps.glossary.linking import link_terms

    if value is None or value == "":
        return ""
    return mark_safe(link_terms(str(value)))
