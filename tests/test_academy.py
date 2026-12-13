"""Only synthetic fixtures. No real exercise texts, credentials or child data."""
import json
from uuid import uuid4

import pytest
from django.db import IntegrityError, OperationalError, transaction
from django.test import Client
from django.urls import reverse
from hypothesis import given, strategies as st

from apps.accounts.services import create_child, create_parent
from apps.content.models import (
    BookEdition, BookPage, ContentRevision, Exercise, Skill, SourceExercise, Subject, Topic, Unit,
)
from apps.learning.academy import check_answer, parse
from apps.learning.models import AcademyEvent, AcademySession, Attempt

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("value,status", [
    ("4/7", "correct"), ("8 / 14", "correct"), ("4/14", "incorrect"), ("-4/7", "incorrect"),
    ("", "format"), ("1/0", "format"), ("0.5714", "format"), ("4e2", "format"), ("3/7.0", "format"),
    ("7" * 50, "format"), ("1 2/3", "format"), ("1/2/3", "format"), ("3/-4", "format"),
    ("2" * 10, "format"), ("2*2/7", "format"), ("1 0/0", "format"), ("٤/٧", "format"),
])
def test_fraction(value, status):
    assert check_answer(value, {"answer": "4/7"})[0] == status


@given(st.integers(1, 1000000))
def test_equivalence(factor):
    raw = f"{13 * factor}/{21 * factor}"
    assert check_answer(raw, {"answer": "13/21"})[0] == "correct"
    assert check_answer(raw, {"answer": "13/21", "require_reduced": True})[0] == (
        "correct" if factor == 1 else "reduce"
    )


def test_mixed_and_zero():
    assert parse("-1 1/2", mixed=True) == parse("-3/2")
    assert parse("0")[0] == 0
    assert parse("−3/2") == parse("-3/2")
    with pytest.raises(ValueError):
        parse("1 2/2", mixed=True)


def post(client, op, data):
    return client.post(reverse("academy_interact", args=[op]), data, content_type="application/json")


@pytest.fixture
def pilot(family, client, settings):
    settings.ACADEMY_MATH_P0 = True
    parent, child = family
    client.force_login(child.user)
    subj = Subject.objects.create(code="math", title="Test")
    unit = Unit.objects.create(subject=subj, external_key="u")
    topic = Topic.objects.create(unit=unit, external_key="t")
    skill = Skill.objects.create(topic=topic, external_key="s")
    ex = Exercise.objects.create(skill=skill, external_key="e", type="fraction_input", status="draft")
    edition = BookEdition.objects.create(subject=subj, part=1, year=2025, grade=5, language="be",
                                         sha256="a"*64, code="synthetic", title="test", authors="test")
    edition.families.add(parent.family)
    page = BookPage.objects.create(edition=edition, printed=4, pdf_index=8)
    pos = SourceExercise.objects.create(address="sample", page=page, section=2, number=9, letter="a",
                                         ordinal=1, exercise=ex, skill_code="FR-ADD-S")
    revision = ContentRevision.objects.create(position=pos, digest="b"*64, data={
        "prompt": "Example", "answer": "4/7", "solution": "Hidden solution", "hints": ["Hint A", "Hint B"],
    })
    ContentRevision.objects.filter(pk=revision.pk).update(stage="published")
    return {"revision": revision.pk, "position_id": pos.pk, "request_id": str(uuid4())}


def change(state, **extra):
    return {k: state[k] for k in ("revision", "position_id", "session_id", "state_version")} | {
        "request_id": str(uuid4()), **extra
    }


def test_help_on_demand_and_replay(pilot, client):
    url = reverse("academy_position", args=[pilot["revision"]])
    assert client.get(url).json()["prompt"] == "Example"
    assert not AcademySession.objects.exists()
    state = post(client, "start", pilot).json()
    assert post(client, "help", change(state, level=2)).status_code == 409
    for _ in range(5):
        state = post(client, "check", change(state, answer="4/14")).json()
        assert state["status"] == "incorrect" and state["answer"] == "4/14"
        assert not state["solution_seen"] and state["help_level"] == 0
        raw = client.get(url).content
        assert all(item not in raw for item in (b"4/7", b"Hidden solution", b"Hint A"))
    state = post(client, "help", change(state, level=1)).json()
    assert state["feedback"] == "Hint A"
    state = post(client, "help", change(state, level=2)).json()
    assert state["feedback"] == "Hint B"
    state = post(client, "help", change(state, level="solution")).json()
    assert state["feedback"] == "Hidden solution"
    resumed = client.get(url).json()["session"]
    assert resumed["solution_seen"] and resumed["answer"] == "4/14"
    payload = change(resumed, answer="8/14")
    done = post(client, "check", payload).json()
    assert done["category"] == "after_solution"
    assert post(client, "check", payload).json() == done
    assert post(client, "check", payload | {"answer": "2"}).status_code == 409
    assert post(client, "check", change(done, answer="4/7")).json()["category"] == "repeat"
    assert AcademyEvent.objects.filter(operation="check").count() == 7
    assert not Attempt.objects.exists()


@pytest.mark.parametrize("op,extra,expected", [
    ("check", {"answer": "1/0"}, "independent"), ("check", {"answer": "2/7"}, "corrected"),
    ("help", {"level": "solution"}, "after_solution"), ("help", {"level": 1}, "assisted"),
])
def test_categories(pilot, client, op, extra, expected):
    state = post(client, "start", pilot).json()
    state = post(client, op, change(state, **extra)).json()
    assert post(client, "check", change(state, answer="4/7")).json()["category"] == expected


def test_atomic_offline_retry_and_conflict(pilot, client, monkeypatch):
    state = post(client, "start", pilot).json()
    change1 = change(state, answer="0")
    with monkeypatch.context() as patch:
        def fail(**kw):
            raise OperationalError
        patch.setattr(AcademyEvent.objects, "create", fail)
        assert post(client, "save", change1).status_code == 503
    assert AcademySession.objects.get().state_version == 0
    saved = post(client, "save", change1).json()
    assert post(client, "save", change1).json() == saved
    assert post(client, "save", change(state, answer="2")).status_code == 409
    assert AcademySession.objects.get().draft == "0"


def test_access_and_csrf(pilot, client, family, settings):
    url = reverse("academy_position", args=[pilot["revision"]])
    state = post(client, "start", pilot).json()
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(family[1].user)
    assert post(strict, "start", pilot).status_code == 403
    assert "no-store" in client.get(url)["Cache-Control"]
    assert client.get(reverse("academy_interact", args=["check"])).status_code == 405
    client.force_login(family[0].user)
    assert client.get(url).status_code == 404
    other = create_parent("test-other", str(uuid4()))
    sibling = create_child(other.family, "other-child", "Test", pin="3528")
    client.force_login(sibling.user)
    assert client.get(url).status_code == 404
    assert post(client, "start", pilot).status_code == 404
    BookEdition.objects.get().families.add(other.family)
    assert post(client, "save", change(state, answer="1")).status_code == 404
    client.force_login(family[1].user)
    settings.ACADEMY_MATH_P0 = False
    assert client.get(url).status_code == 404
    settings.ACADEMY_MATH_P0 = True
    ContentRevision.objects.update(stage="archived")
    assert post(client, "start", pilot).status_code == 404


def test_limits(pilot, client):
    state = post(client, "start", pilot).json()
    for bad in [None, "x"*257, "\x00", ["1/7"], {"answer": 2}]:
        assert post(client, "save", change(state, answer=bad)).status_code == 400
    assert post(client, "start", pilot | {"request_id": "bad"}).status_code == 400
    assert post(client, "start", pilot | {"revision": True}).status_code == 400
    assert post(client, "start", pilot | {"unexpected": True}).status_code == 400
    assert post(client, "save", change(state, answer="2"*200)).json()["status"] == "saved"
    assert post(client, "save", change(state, answer="3"*5000)).status_code == 400


def test_revision_constraints(pilot):
    rev = ContentRevision.objects.get()
    with pytest.raises(ValueError):
        rev.save()
    with pytest.raises(IntegrityError), transaction.atomic():
        ContentRevision.objects.create(position=rev.position, digest=rev.digest, data=rev.data)
    duplicate = ContentRevision.objects.create(position=rev.position, digest="c"*64, data=rev.data)
    with pytest.raises(IntegrityError), transaction.atomic():
        ContentRevision.objects.filter(pk=duplicate.pk).update(stage="published")


def test_no_external_ai_or_html_execution(pilot, client, monkeypatch):
    import socket

    def reject(*args, **kwargs):
        pytest.fail("A deterministic operation tried to open a network connection")
    monkeypatch.setattr(socket.socket, "connect", reject)
    state = post(client, "start", pilot).json()
    draft = "<b>plain text</b>"
    state = post(client, "save", change(state, answer=draft)).json()
    response = client.get(reverse("academy_position", args=[pilot["revision"]]))
    assert response["Content-Type"] == "application/json"
    assert response.json()["session"]["answer"] == draft
    state = post(client, "help", change(state, level="solution")).json()
    assert state["feedback"] == "Hidden solution"
    assert post(client, "check", change(state, answer="4/7")).json()["category"] == "after_solution"


def test_api_rate_limit(pilot, client, family):
    from django.core.cache import cache
    cache.set(f"academy:write:{family[1].pk}", 119, timeout=60)
    assert post(client, "start", pilot).status_code == 200
    assert post(client, "start", pilot).status_code == 429
    assert AcademyEvent.objects.count() == 1


def test_revoking_family_invalidates_replay(pilot, client, family):
    state = post(client, "start", pilot).json()
    req = change(state, level="solution")
    assert post(client, "help", req).status_code == 200
    BookEdition.objects.get().families.remove(family[0].family)
    assert post(client, "help", req).status_code == 404
    assert client.get(reverse("academy_position", args=[pilot["revision"]])).status_code == 404
