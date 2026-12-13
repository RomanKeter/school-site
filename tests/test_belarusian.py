"""Белорусский язык (этап 3, D-800..D-807): контент, диктант be-BY, урок Ср/Сб, плитка, карта, кабинет родителя."""
import datetime as dt
from pathlib import Path

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.content.models import Exercise, Skill
from apps.learning.ru_types import check_dictation
from apps.learning.models import Block
from apps.missions.builder import ensure_mission

from .conftest import map_pages_html
from .test_integration import login_child

BASE = Path(__file__).resolve().parent.parent / "content_samples"


@pytest.fixture
def by(content):
    from apps.content.management.commands.seed_demo import BY_FILES

    for n in BY_FILES:
        call_command("import_content", str(BASE / n), update=True)


def _by_exercises():
    return Exercise.objects.filter(skill__topic__unit__subject__code="by")


def test_by_content_volume_and_shape(by):
    exs = _by_exercises()
    assert exs.count() == 709  # D-800..D-807: 6 юнитов, 42 правила, 709 заданий (565 + 144 новых)
    skills = Skill.objects.filter(topic__unit__subject__code="by")
    assert skills.count() == 42
    assert Skill.objects.filter(topic__unit__subject__code="by", exercises__isnull=False).distinct().count() == 42
    for s in skills:
        assert s.rule_card and (s.worked_example or {}).get("steps"), s.external_key
    types = set(exs.values_list("type", flat=True))
    assert {"fill_letters", "punctuation", "single_choice", "categorize", "dictation", "number_input"} <= types
    assert "morphemes" not in types  # D-802: состава слова в программе V класса по белорусскому нет
    for ex in exs.filter(type="dictation"):
        assert (ex.payload or {}).get("lang") == "be-BY", ex.external_key  # D-803
    for ex in exs.filter(type="punctuation"):
        n = len(ex.payload["words"])
        assert all(0 <= c < n - 1 for c in ex.answer["commas"]), ex.external_key
    for ex in exs.filter(type="fill_letters"):
        ids = {o["id"] for o in ex.payload["options"]}
        assert set(ex.answer["correct"]) <= ids and len(ex.payload["parts"]) == 2, ex.external_key


def test_dictation_checker_belarusian_letters():
    """D-803: і, ў, апостраф понимаются; для белорусского ё не заменяется на е."""
    payload = {"lang": "be-BY"}
    ans = {"value": "Вёска маей сяброўкі стаіць над ракой."}
    assert check_dictation(payload, ans, {"value": "Вёска маей сяброўкі стаіць над ракой."}).correct
    assert check_dictation(payload, ans, "Вёска маей сяброўкі стаіць над ракой.").correct
    # ў и апострофы ’ ʼ приводятся
    assert check_dictation({"lang": "be-BY"}, {"value": "пяц’ ёў"}, {"value": "пяц’ ёў"}).correct
    # в белорусском ё пишется всегда: «веска» вместо «вёска» — ошибка
    r = check_dictation(payload, {"value": "вёска"}, {"value": "веска"})
    assert not r.correct
    # а в русском диктанте ё → е допустимо
    assert check_dictation({}, {"value": "мёд"}, {"value": "мед"}).correct


def test_every_by_exercise_renders_and_hides_answer(client, family, by):
    _, child = family
    login_child(client, child)
    for ex in _by_exercises():
        b = Block.objects.create(child=child, kind="free", title="t", queue=[{"t": "ex", "id": ex.id}])
        r = client.get(reverse("play_block", args=[b.id]))
        html = r.content.decode()
        assert r.status_code == 200 and "taskform" in html and "subj-by" in html, ex.external_key
        assert ex.payload.get("explain", "") not in html, ex.external_key  # пояснение — только после ответа
        if ex.type == "dictation":
            assert ex.answer["value"] not in html, ex.external_key  # текст диктанта — только в base64 для озвучки
            assert 'data-lang="be-BY"' in html, ex.external_key


def test_by_map_and_home_tile(client, family, by):
    _, child = family
    login_child(client, child)
    r = client.get(reverse("map", args=["by"]))
    assert r.status_code == 200
    body = map_pages_html(client, "by")
    assert "Фанетыка" in body or "Сінтаксіс" in body
    assert reverse("map", args=["by"]) in client.get(reverse("home")).content.decode()


def test_wednesday_and_saturday_lesson_is_belarusian(family, by):
    """D-805: Пн/Пт/Вс — математика, Вт/Чт — русский, Ср/Сб — белорусский."""
    from django.utils import timezone

    from apps.learning.models import DiagnosticResult
    _, child = family
    DiagnosticResult.objects.create(child=child, completed_at=timezone.now())
    for day in (dt.date(2026, 3, 4), dt.date(2026, 3, 7)):  # среда, суббота
        mission = ensure_mission(child, day)
        lesson = mission.blocks.get(kind="lesson")
        assert lesson.subject_code == "by", day
        assert lesson.skill.topic.unit.subject.code == "by"
    mon = ensure_mission(child, dt.date(2026, 3, 9))
    assert mon.blocks.get(kind="lesson").subject_code == "math"


def test_parent_dashboard_lists_belarusian(client, family, by):
    parent, _ = family
    client.force_login(parent.user)
    html = client.get("/parent/").content.decode()
    assert "Белорусский язык" in html


def test_badge_mova_friend_seeded(by):
    """D-806: значок «Сябар мовы» за 10 освоенных правил белорусского."""
    from apps.rewards.models import Badge
    badge = Badge.objects.get(code="mova_friend")
    assert badge.title == "Сябар мовы"
    assert badge.rule["subject"] == "by" and badge.rule["value"] == 10
