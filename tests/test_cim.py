"""Человек и мир (этап 3-cim): контент, валидность ответов, плитка на домашней, карта."""
from pathlib import Path

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.content.models import Exercise, Skill

from .conftest import map_pages_html
from .test_integration import login_child

BASE = Path(__file__).resolve().parent.parent / "content_samples"


@pytest.fixture
def cim(content):
    from apps.content.management.commands.seed_demo import CIM_FILES

    for n in CIM_FILES:
        call_command("import_content", str(BASE / n), update=True)


def _cim_exercises():
    return Exercise.objects.filter(skill__topic__unit__subject__code="cim")


def test_cim_content_volume_and_shape(cim):
    exs = _cim_exercises()
    # D-900 + доп. тренировка: 36 навыков, не меньше 20 заданий в каждом (720)
    assert exs.count() == 720
    skills = Skill.objects.filter(topic__unit__subject__code="cim")
    assert skills.count() == 36
    assert Skill.objects.filter(topic__unit__subject__code="cim", exercises__isnull=False).distinct().count() == 36
    for s in skills:
        assert s.rule_card and (s.worked_example or {}).get("steps"), s.external_key
    types = set(exs.values_list("type", flat=True))
    assert {"single_choice", "number_input", "categorize"} <= types
    for ex in exs:
        assert (ex.payload or {}).get("explain"), ex.external_key


def test_every_cim_exercise_has_valid_answer(cim):
    for ex in _cim_exercises():
        ans = ex.answer or {}
        if ex.type == "single_choice":
            ids = {o["id"] for o in ex.payload.get("options", [])}
            assert ans.get("correct") and set(ans["correct"]) <= ids, ex.external_key
        elif ex.type == "number_input":
            assert isinstance(ans.get("value"), int), ex.external_key
        elif ex.type == "categorize":
            buckets = {b["id"] for b in ex.payload.get("buckets", [])}
            assert ans.get("buckets") and set(ans["buckets"]) == buckets, ex.external_key
            items = {i["id"] for i in ex.payload.get("items", [])}
            flat = {w for words in ans["buckets"].values() for w in words}
            assert flat == items, ex.external_key


def test_cim_map_and_home_tile(client, family, cim):
    _, child = family
    login_child(client, child)
    r = client.get(reverse("map", args=["cim"]))
    assert r.status_code == 200
    body = map_pages_html(client, "cim")
    assert "Природа родного края" in body and "Здоровье и безопасность" in body
    for title in ("Введение. Мир вокруг нас", "Земля и Вселенная", "Как люди открывали Землю", "Природа Земли"):
        assert title in body, title
    assert reverse("map", args=["cim"]) in client.get(reverse("home")).content.decode()
