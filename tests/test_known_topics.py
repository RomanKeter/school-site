"""Отметка знакомых тем: «Знаю, пропустить», без теста и без звёзд."""
import json

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.accounts.services import create_child, create_parent
from apps.content.models import Skill
from apps.learning.known import (
    is_known,
    known_skill_ids,
    mark_known,
    mark_until,
    payload_for,
    unmark_known,
)
from apps.learning.mastery import is_unlocked
from apps.learning.models import Block, KnownTopic, SkillMastery
from apps.learning.offline import build_library, build_package, sync_batch
from apps.missions.builder import current_skill, ensure_mission
from apps.rewards.models import StarTransaction
from tests.test_integration import login_child
from tests.test_math_content import MATH_FILES
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent.parent / "content_samples"


@pytest.fixture
def math_full(db):
    for n in MATH_FILES:
        call_command("import_content", str(SAMPLES / n), update=True)


@pytest.fixture
def family_b(db):
    parent = create_parent("parentB", "VeryLongPass123", family_name="Семья Б")
    child = create_child(parent.family, "kidB", "Боря", avatar_code="fox", pin="1234")
    child.settings.quiet_from = child.settings.quiet_to
    child.settings.save()
    return parent, child


def _math_skills():
    return list(
        Skill.objects.filter(topic__unit__subject__code="math", status="published")
        .select_related("topic")
        .order_by("topic__unit__order", "topic__order", "order", "id")
    )


def test_known_status_unlocks_next():
    assert is_unlocked(["known"])
    assert is_unlocked(["known", "mastered"])
    assert not is_unlocked(["known", "learning"])


def test_mark_and_unmark_no_stars(family, content):
    _, child = family
    skill = Skill.objects.filter(status="published", topic__unit__subject__code="math").order_by("id").first()
    assert skill
    assert mark_known(child, skill) == 1
    assert mark_known(child, skill) == 0  # идемпотентно
    assert is_known(child, skill)
    assert KnownTopic.objects.filter(child=child, skill=skill).count() == 1
    assert StarTransaction.objects.filter(child=child).count() == 0
    assert not SkillMastery.objects.filter(child=child, skill=skill, status="mastered").exists()
    assert unmark_known(child, skill) == 1
    assert not is_known(child, skill)


def test_mark_until_skips_prefix(family, math_full):
    _, child = family
    skills = _math_skills()
    assert len(skills) >= 10
    created = mark_until(child, skills[4])
    assert created == 5
    assert known_skill_ids(child) == {s.id for s in skills[:5]}
    nxt = current_skill(child, "math")
    assert nxt == skills[5]


def test_current_skill_skips_known_and_unlocks(family, math_full):
    _, child = family
    skills = _math_skills()
    mark_known(child, skills[0])
    assert current_skill(child, "math") == skills[1]
    # знакомая тема не попадает в миссию дня как урок
    from datetime import date
    mission = ensure_mission(child, date(2026, 3, 2))  # понедельник — математика
    lesson = next((b for b in mission.blocks.all() if b.kind == "lesson"), None)
    if lesson and lesson.skill_id:
        assert lesson.skill_id != skills[0].id


def test_map_shows_known_and_mark_controls(client, family, math_full):
    _, child = family
    login_child(client, child)
    skills = _math_skills()
    url = reverse("map", args=["math"])
    html = client.get(url, {"page": 1}).content.decode()
    assert "Отметить знакомые темы" in html
    assert "Знаю, пропустить" in html or "Знаю" in html
    assert html.count('class="island') == 12
    assert "known.svg" in html  # легенда

    r = client.post(reverse("mark_known", args=[skills[0].id]), follow=True)
    assert r.status_code == 200
    html = r.content.decode()
    assert "is-known" in html
    assert "Знаю" in html
    assert skills[0].title in html

    # снять отметку
    r = client.post(reverse("mark_known", args=[skills[0].id]), {"action": "unmark"}, follow=True)
    assert r.status_code == 200
    assert not is_known(child, skills[0])


def test_bulk_mode_and_until_shortcut(client, family, math_full):
    _, child = family
    login_child(client, child)
    skills = _math_skills()
    url = reverse("map", args=["math"])
    html = client.get(url, {"mark": "1", "page": 1}).content.decode()
    assert "Отметить знакомые темы" not in html or "Готово" in html
    assert "Готово" in html
    assert "Все темы до этой" in html
    assert "is-marking" in html
    assert "mark=1" in html
    assert html.count("Все темы до этой") == 12

    r = client.post(
        reverse("mark_known_until", args=[skills[2].id]),
        {"mark": "1", "page": "1"},
        follow=True,
    )
    assert r.status_code == 200
    assert known_skill_ids(child) == {s.id for s in skills[:3]}
    html = r.content.decode()
    assert "is-marking" in html
    assert html.count("is-known") >= 3


def test_topic_page_mark_and_undo(client, family, math_full):
    _, child = family
    login_child(client, child)
    skill = _math_skills()[0]
    url = reverse("topic_page", args=[skill.id])
    html = client.get(url).content.decode()
    assert skill.title in html
    assert "Знаю, пропустить" in html
    # описание темы — разметка, не сырые **
    if skill.description and "**" in skill.description:
        assert "**" not in html
    r = client.post(reverse("mark_known", args=[skill.id]), {"action": "mark", "next": "topic"}, follow=True)
    assert r.status_code == 200
    html = r.content.decode()
    assert "Вернуть в обучение" in html
    assert is_known(child, skill)
    r = client.post(reverse("mark_known", args=[skill.id]), {"action": "unmark", "next": "topic"}, follow=True)
    assert "Знаю, пропустить" in r.content.decode()
    assert not is_known(child, skill)


def test_family_isolation(client, family, family_b, math_full):
    _, child_a = family
    _, child_b = family_b
    skills = _math_skills()
    mark_known(child_a, skills[:4])
    assert known_skill_ids(child_b) == set()

    login_child(client, child_b)
    html = client.get(reverse("map", args=["math"]), {"page": 1}).content.decode()
    assert "is-known" not in html
    # попытка снять чужую отметку ничего не меняет у семьи А
    client.post(reverse("mark_known", args=[skills[0].id]), {"action": "unmark"})
    assert is_known(child_a, skills[0])
    assert not is_known(child_b, skills[0])

    lib_b = build_library(child_b)
    assert lib_b["child"]["known_topics"]["skill_ids"] == []
    lib_a = build_library(child_a)
    assert set(lib_a["child"]["known_topics"]["skill_ids"]) == {s.id for s in skills[:4]}


def test_library_and_sync_contract(client, family, math_full):
    _, child = family
    skills = _math_skills()
    mark_known(child, skills[:2])
    login_child(client, child)
    lib = client.get("/offline/library/data/").json()
    known = lib["child"]["known_topics"]
    assert set(known["skill_ids"]) == {skills[0].id, skills[1].id}
    # флаги на навыках
    flagged = [sk for s in lib["subjects"] for u in s["units"] for t in u["topics"] for sk in t["skills"] if sk.get("known")]
    assert {sk["id"] for sk in flagged} == {skills[0].id, skills[1].id}

    pkg = build_package(child)
    assert set(pkg["child"]["known_topics"]["skill_ids"]) == {skills[0].id, skills[1].id}

    # sync: set
    body = {"items": [], "known_topics": {"skill_ids": [skills[5].id], "action": "set"}}
    r = client.post("/offline/sync/", data=json.dumps(body), content_type="application/json")
    assert r.status_code == 200 and r.json()["ok"]
    assert known_skill_ids(child) == {skills[5].id}

    # sync: add via item type
    body = {"items": [{"type": "known_topic", "skill_id": skills[6].id, "known": True}]}
    r = client.post("/offline/sync/", data=json.dumps(body), content_type="application/json")
    assert r.status_code == 200 and r.json()["ok"]
    assert known_skill_ids(child) == {skills[5].id, skills[6].id}

    # sync: remove
    body = {"items": [{"type": "known_topic", "skill_id": skills[5].id, "known": False}]}
    r = client.post("/offline/sync/", data=json.dumps(body), content_type="application/json")
    assert known_skill_ids(child) == {skills[6].id}

    # topic_ids раскрываются в навыки
    topic_id = skills[0].topic_id
    body = {"items": [], "known_topics": {"topic_ids": [topic_id], "action": "add"}}
    r = client.post("/offline/sync/", data=json.dumps(body), content_type="application/json")
    assert r.json()["ok"]
    topic_skills = set(Skill.objects.filter(topic_id=topic_id, status="published").values_list("id", flat=True))
    assert topic_skills <= known_skill_ids(child)


def test_htmx_mark_returns_list_partial(client, family, math_full):
    _, child = family
    login_child(client, child)
    skill = _math_skills()[0]
    r = client.post(
        reverse("mark_known", args=[skill.id]),
        {"page": "1", "action": "mark"},
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 200
    html = r.content.decode()
    assert "<html" not in html.lower()
    assert 'id="topic-list"' in html
    assert "is-known" in html
    assert is_known(child, skill)


def test_skip_open_lesson_awards_no_stars(family, content):
    _, child = family
    skill = Skill.objects.filter(status="published", topic__unit__subject__code="math").order_by("id").first()
    block = Block.objects.create(
        child=child, kind="lesson", title=skill.title, skill=skill,
        subject_code="math", queue=[{"t": "worked", "skill": skill.id}], status="in_progress",
    )
    mark_known(child, skill)
    block.refresh_from_db()
    assert block.status == "done"
    assert block.meta.get("skipped_as_known") is True
    assert StarTransaction.objects.filter(child=child).count() == 0
