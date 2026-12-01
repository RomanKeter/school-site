"""Помощники генератора контента «Человек и мир» (cim). Переиспользуют _ru_lib; меняется только
код предмета. Контент на русском (предмет в русскоязычной школе РБ)."""
from _ru_lib import CAT, NUM, PU, SC, skill, topic, write  # noqa: F401


def unit(key, title, order, quarter, topics):
    import _ru_lib as R

    u = R.unit(key, title, order, quarter, topics)
    u["subject"] = "cim"
    return u
