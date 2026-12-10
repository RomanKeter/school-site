"""Navigation for the imported fifth-grade mathematics textbook."""
from functools import lru_cache
import json
from pathlib import Path

from django.conf import settings


def book_root() -> Path:
    return settings.MATH_TEXTBOOK_ROOT


@lru_cache(maxsize=2)
def _load_catalog(path, modified):
    return json.loads(path.read_text(encoding="utf-8"))


def catalog():
    path = book_root() / "catalog.json"
    try:
        return _load_catalog(path, path.stat().st_mtime_ns)
    except FileNotFoundError:
        return None


def find_lesson(key):
    book = catalog()
    return next((lesson for lesson in book["lessons"] if lesson["key"] == key), None) if book else None
