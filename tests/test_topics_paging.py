"""Страницы списка тем (по 12) и переход HTMX."""

from pathlib import Path

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.content.models import Skill
from apps.learning.models import SkillMastery
from apps.learning.paging import (
    PAGE_SIZE,
    current_island_index,
    page_count,
    page_for_index,
    paginate,
    requested_page,
)

from .conftest import map_pages_html
from .test_integration import login_child
from .test_math_content import MATH_FILES

SAMPLES = Path(__file__).resolve().parent.parent / "content_samples"


@pytest.fixture
def math_full(db):
    for n in MATH_FILES:
        call_command("import_content", str(SAMPLES / n), update=True)


@pytest.fixture
def ru(content):
    from apps.content.management.commands.seed_demo import RU_FILES

    for n in RU_FILES:
        call_command("import_content", str(SAMPLES / n), update=True)


@pytest.fixture
def cim(content):
    from apps.content.management.commands.seed_demo import CIM_FILES

    for n in CIM_FILES:
        call_command("import_content", str(SAMPLES / n), update=True)


class _Req:
    def __init__(self, page=None):
        self.GET = {} if page is None else {"page": page}


def test_page_helpers():
    assert PAGE_SIZE == 12
    assert page_count(0) == 1
    assert page_count(12) == 1
    assert page_count(13) == 2
    assert page_count(39) == 4
    assert page_for_index(0) == 1
    assert page_for_index(11) == 1
    assert page_for_index(12) == 2
    assert page_for_index(14) == 2
    assert requested_page(_Req(None), default=3) == 3
    assert requested_page(_Req("2")) == 2
    assert requested_page(_Req("0")) == 1
    assert requested_page(_Req("nope"), default=4) == 4
    p = paginate(list(range(39)), 4)
    assert p["items"] == [36, 37, 38] and p["page"] == 4 and p["show_pager"]
    p = paginate(list(range(39)), 99)
    assert p["page"] == 4
    p = paginate(list(range(5)), 1)
    assert p["show_pager"] is False and p["items"] == [0, 1, 2, 3, 4]
    islands = [
        {"locked": False, "status": "mastered"},
        {"locked": False, "status": "mastered"},
        {"locked": False, "status": "learning"},
        {"locked": False, "status": "not_started"},
    ]
    assert current_island_index(islands) == 2
    islands[2]["status"] = "not_started"
    assert current_island_index(islands) == 2
    for it in islands:
        it["status"] = "mastered"
    assert current_island_index(islands) == 0


def test_math_map_paginates_twelve_per_page(client, family, math_full):
    _, child = family
    login_child(client, child)
    url = reverse("map", args=["math"])
    page1 = client.get(url, {"page": 1})
    html = page1.content.decode()
    assert page1.status_code == 200
    assert html.count('class="island') == 12
    assert "Чтение, запись и сравнение натуральных чисел" in html
    assert "Наибольший общий делитель (НОД)" not in html
    assert "1 из 4" in html
    assert "pager-next" in html and 'href="' in html
    assert "Дальше" in html

    page2 = client.get(url, {"page": 2}).content.decode()
    assert page2.count('class="island') == 12
    assert "Наибольший общий делитель (НОД)" in page2
    assert "Чтение, запись и сравнение натуральных чисел" not in page2
    assert "2 из 4" in page2

    page4 = client.get(url, {"page": 4}).content.decode()
    assert 1 <= page4.count('class="island') <= 12
    assert page4.count('class="island') == 3
    assert "Таблицы, столбчатые и линейные диаграммы" in page4
    assert "4 из 4" in page4
    assert "pager-next is-off" in page4

    overflow = client.get(url, {"page": 99}).content.decode()
    assert "4 из 4" in overflow
    assert "Таблицы, столбчатые и линейные диаграммы" in overflow

    all_html = map_pages_html(client, "math")
    assert all_html.count('class="island') == 39
    assert "Умножение дробей и взаимно обратные числа" in all_html
    assert "Параллельные и перпендикулярные прямые" in all_html


def test_map_opens_page_with_current_topic(client, family, math_full):
    _, child = family
    login_child(client, child)
    skills = list(
        Skill.objects.filter(topic__unit__subject__code="math", status="published")
        .order_by("topic__unit__order", "topic__order", "order")
    )
    assert len(skills) == 39
    for sk in skills[:14]:
        SkillMastery.objects.create(child=child, skill=sk, status="mastered")
    current = skills[14]
    SkillMastery.objects.create(child=child, skill=current, status="learning")

    html = client.get(reverse("map", args=["math"])).content.decode()
    assert "2 из 4" in html
    assert current.title in html
    assert "Сейчас" in html
    assert 'island ' in html and " current" in html
    assert skills[0].title not in html
    assert skills[12].title in html  # first of page 2


def test_map_htmx_returns_list_partial(client, family, math_full):
    _, child = family
    login_child(client, child)
    r = client.get(reverse("map", args=["math"]), {"page": 2}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    html = r.content.decode()
    assert "<html" not in html.lower()
    assert 'id="topic-list"' in html
    assert "2 из 4" in html
    assert "Наибольший общий делитель (НОД)" in html
    assert html.count('class="island') == 12
    assert "class=\"topbar\"" not in html


def test_cim_and_ru_maps_keep_unit_headers_across_pages(client, family, ru, cim):
    # ru fixture already pulls content; cim fixture also depends on content
    _, child = family
    login_child(client, child)
    ru_html = map_pages_html(client, "ru")
    for title in ("Повторение: состав слова и орфограммы", "Фонетика, графика, орфоэпия", "Лексика", "Диктанты"):
        assert f'<h2 class="sea-unit">{title}</h2>' in ru_html
    assert ru_html.count('class="island') == 52
    page1 = client.get(reverse("map", args=["ru"]), {"page": 1}).content.decode()
    assert page1.count('class="island') == 12
    assert page1.count("1 из 5") >= 1

    cim_html = map_pages_html(client, "cim")
    assert "Природа родного края" in cim_html and "Здоровье и безопасность" in cim_html
    for title in ("Введение. Мир вокруг нас", "Земля и Вселенная", "Как люди открывали Землю", "Природа Земли"):
        assert title in cim_html


def test_en_map_second_page_has_later_topics(client, family, content):
    _, child = family
    login_child(client, child)
    page1 = client.get(reverse("map", args=["en"]), {"page": 1}).content.decode()
    assert "was / were" in page1
    assert page1.count('class="island') == 12
    assert "1 из 2" in page1
    page2 = client.get(reverse("map", args=["en"]), {"page": 2}).content.decode()
    assert "Future Simple" in page2
    assert "should / shouldn" in page2
    assert "must / mustn" in page2
    assert page2.count('class="island') <= 15



def test_map_rows_are_clickable_forms(client, family, math_full):
    """Вся строка темы — одна кнопка-форма, без отдельной большой «Учить урок»."""
    _, child = family
    login_child(client, child)
    html = client.get(reverse("map", args=["math"]), {"page": 1}).content.decode()
    assert html.count('class="topic-form"') + html.count('class="island locked"') == 12
    assert 'type="submit" class="island' in html
    assert " current" in html
    assert "min-height:48px" not in html
    assert 'class="btn small"' not in html
    assert "practice/" in html
