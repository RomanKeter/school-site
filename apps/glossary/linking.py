"""Ссылки терминов: в готовом HTML объяснения находим слова из базы и делаем их неприметными ссылками.

Ссылка ведёт на /terms/<slug>/, оттуда стрелка в левом верхнем углу возвращает к заданию.
Ставим не больше MAX_LINKS ссылок на текст и каждый термин — только один раз.
"""
from __future__ import annotations

import re
from functools import lru_cache

from django.urls import reverse
from django.utils.html import escape

MAX_LINKS = 4
_TAG = re.compile(r"(<[^>]+>)")


@lru_cache(maxsize=4)
def _compiled(version):
    from .models import Term

    pairs = []
    for slug, title, forms in Term.objects.values_list("slug", "title", "forms"):
        for f in set([title] + list(forms or [])):
            f = (f or "").strip()
            if len(f) >= 3:
                pairs.append((f, slug))
    pairs.sort(key=lambda p: -len(p[0]))
    if not pairs:
        return None, {}
    parts, lookup = [], {}
    for f, slug in pairs:
        key = f if f.isupper() else f.lower()
        lookup.setdefault(key, slug)
        esc = re.escape(f)
        parts.append(esc if f.isupper() else "(?i:" + esc + ")")
    rx = re.compile(r"(?<![\w-])(" + "|".join(parts) + r")(?![\w-])")
    return rx, lookup


def _version():
    from .models import Term

    try:
        return Term.objects.count(), Term.objects.order_by("-id").values_list("id", flat=True).first()
    except Exception:  # таблицы ещё нет (до миграции)
        return None


def link_terms(html: str, exclude: str = "") -> str:
    v = _version()
    if not html or not v or not v[0]:
        return html
    rx, lookup = _compiled(v)
    if rx is None:
        return html
    used, count = set([exclude]) if exclude else set(), 0
    out, in_link = [], 0
    for chunk in _TAG.split(str(html)):
        if not chunk:
            continue
        if chunk.startswith("<"):
            low = chunk[:3].lower()
            if low.startswith("<a ") or low == "<a>":
                in_link += 1
            elif chunk.lower().startswith("</a"):
                in_link = max(0, in_link - 1)
            out.append(chunk)
            continue
        if in_link or count >= MAX_LINKS:
            out.append(chunk)
            continue

        def repl(m):
            nonlocal count
            word = m.group(1)
            slug = lookup.get(word if word.isupper() else word.lower())
            if not slug or slug in used or count >= MAX_LINKS:
                return word
            used.add(slug)
            count += 1
            url = reverse("term_detail", args=[slug])
            return f'<a class="term-link" href="{url}" data-term="{escape(slug)}">{word}</a>'

        out.append(rx.sub(repl, chunk))
    return "".join(out)
