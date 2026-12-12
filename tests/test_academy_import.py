from copy import deepcopy
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied

from apps.content.academy_import import EDITION_SHA, Stage, import_pack, transition
from apps.content.models import BookEdition, ContentRevision, Exercise, SourceExercise, Subject

pytestmark = pytest.mark.django_db


@pytest.fixture
def pack():
    Subject.objects.create(code="math", title="Test")
    rows = []
    for number, letters, length in [(109, "абв", 4), (111, "абвгдежз", 3), (1, [""], 5)]:
        for letter in letters:
            for i in range(1, length + 1):
                figure = number == 1
                row = dict(number=number, letter=letter, ordinal=i, section=1 if figure else 5,
                           page=8 if figure else 38, index=171 if figure else 201,
                           author_help=True, source="source", prompt="Test", expression="",
                           skill="FR-PART", answer="1/2", hints=["A", "B"], solution="1/2", require_reduced=False)
                if figure:
                    row["figure"] = dict(kind="segment", parts=2, marked=[1])
                elif number == 109:
                    row.update(expression="1/4+1/4", skill="FR-ADD-S")
                else:
                    row.update(expression="1/6+1/3", skill="FR-ADD-D")
                rows.append(row)
    return dict(schema=1, edition="math-by-5-2025", part=2, subject="math", grade=5, year=2025,
                title="Test edition", language="be", authors="Test", access="family", sha256=EDITION_SHA,
                isbn="978-985-34-0202-5", positions=rows)


def test_idempotent(pack):
    assert import_pack(pack) == 41
    assert not BookEdition.objects.exists() and not Exercise.objects.exists()
    assert import_pack(pack, False) == 41
    assert import_pack(pack, False) == 0
    assert SourceExercise.objects.count() == 41
    assert not Exercise.objects.exclude(status="draft").exists()
    assert not ContentRevision.objects.exclude(stage="draft").exists()
    assert not BookEdition.objects.get().families.exists()
    assert not Exercise.objects.exclude(answer={}).exists()


@pytest.mark.parametrize("bad", [{"number": 113}, {"answer": "3/5"}, {"index": 200}, {"prompt": "<b>"},
                                 {"hints": []}, {"expression": "1/0+2/9"}])
def test_bad_row(pack, bad):
    pack["positions"][4].update(bad)
    with pytest.raises(ValueError):
        import_pack(pack, False)
    assert not ContentRevision.objects.exists()


def test_editorial_gate_and_revision(pack, family):
    import_pack(pack, False)
    rev = ContentRevision.objects.order_by("pk").first()
    with pytest.raises(PermissionDenied):
        transition(rev, Stage.EXTRACTED, family[0].user, "test")
    editor = get_user_model().objects.create_superuser(username="reviewer", password=str(uuid4()))
    with pytest.raises(ValueError):
        transition(rev, Stage.LIVE, editor, "test")
    for step in (Stage.EXTRACTED, Stage.SOURCE, Stage.METHOD, Stage.READY):
        transition(rev, step, editor, "synthetic evidence")
    with pytest.raises(ValueError):
        transition(rev, Stage.LIVE, editor, "before grant")
    BookEdition.objects.get().families.add(family[0].family)
    transition(rev, Stage.LIVE, editor, "synthetic evidence")
    updated = deepcopy(pack)
    updated["positions"][0]["prompt"] = "New"
    assert import_pack(updated, False) == 1
    assert ContentRevision.objects.get(stage=Stage.LIVE).pk == rev.pk
    newer = rev.position.revisions.exclude(pk=rev.pk).get()
    for step in (Stage.EXTRACTED, Stage.SOURCE, Stage.METHOD, Stage.READY, Stage.LIVE):
        transition(newer, step, editor, "synthetic evidence")
    rev.refresh_from_db()
    assert rev.stage == Stage.ARCHIVED and rev.data["prompt"] == "Test"
    assert rev.reviews.count() == 6
    assert ContentRevision.objects.get(stage=Stage.LIVE).pk == newer.pk
