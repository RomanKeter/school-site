from datetime import date, datetime, time, timedelta
from uuid import uuid4

import pytest
from django.urls import reverse

from apps.accounts.services import create_parent
from apps.accounts.utils import local_now
from apps.learning.academy_progress import pause_reason, summarize
from apps.learning.models import DailyActivity
from tests.test_academy import change, pilot, post

DAY = date(2026, 12, 12)


def sequence():
    return [(str(n), DAY + timedelta(days=int(n == 4)), "independent", purpose)
            for n, purpose in enumerate(["practice", "transfer", "practice", "practice", "delayed"])]


def test_window_and_retention():
    seq = sequence()
    assert summarize(seq)["state"] == "освоено"
    assert summarize(seq[:4])["state"] == "закрепляю"
    assert summarize([])["state"] == "изучаю"
    assert summarize(seq[:-1]+[seq[0]])["distinct_window"] == 4
    late = DAY + timedelta(days=4)
    for key in ["a", "b"]:
        seq.append((key, late, "incorrect", "practice"))
    result = summarize(seq)
    assert result["mastered_before"] and result["state"] == "пора освежить"
    assert result["next_optional_review"] == late + timedelta(days=1)


def test_first_attempts_and_support():
    seq = sequence()
    assert summarize([("0", DAY, "incorrect", "")]+seq)["state"] == "освоено"
    for category in ["hint1", "hint2", "solution"]:
        assert summarize([("1", DAY, category, "")]+seq)["distinct_window"] == 4
    for category in ["format", "skip", "unavailable"]:
        assert summarize([("1", DAY, category, "")]+seq)["state"] == "освоено"
    for i in [1, 4]:
        assert summarize([(str(i), DAY, "incorrect", "")]+seq)["state"] != "освоено"
    assert summarize([(k, DAY, c, p) for k, _, c, p in seq])["state"] != "освоено"
    assert summarize([(k, d, "corrected" if k in ("0", "2") else c, p)
                      for k, d, c, p in seq])["state"] != "освоено"


def test_intervals():
    seq = [("0", DAY, "independent", "practice")]
    for n, offset in enumerate([1, 4, 11, 25, 39], 1):
        due = DAY + timedelta(days=offset)
        assert summarize(seq)["next_optional_review"] == due
        seq.append((str(n), due, "independent", "delayed"))


@pytest.mark.django_db
def test_parent_scope_and_no_answers(client, family, pilot):
    parent, child = family
    url = reverse("academy_parent", args=[child.pk])
    assert client.get(url).status_code == 404
    state = post(client, "start", pilot).json()
    post(client, "check", change(state, answer="4/7"))
    client.force_login(parent.user)
    res = client.get(url)
    assert res.json()["skills"]["FR-ADD-S"]["counts"]["independent"] == 1
    assert b"4/7" not in res.content and "no-store" in res["Cache-Control"]
    client.force_login(create_parent("review-other", str(uuid4())).user)
    assert client.get(url).status_code == 404


@pytest.mark.django_db
def test_quiet_hours_and_save(client, family, pilot):
    child = family[1]
    state = post(client, "start", pilot).json()
    cfg = child.settings
    cfg.quiet_from, cfg.quiet_to = time(21), time(6)
    assert pause_reason(child, datetime(2026, 12, 11, 21)) == "quiet"
    assert not pause_reason(child, datetime(2026, 12, 12, 6))
    DailyActivity.objects.create(child=child, date=local_now(child.family).date(), active_seconds=86400)
    assert post(client, "check", change(state, answer="1/2")).json()["status"] == "paused"
    saved = post(client, "save", change(state, answer="1/2")).json()
    assert saved["answer"] == "1/2" and saved["reason"] == "limit"
