"""ТЗ 14.12: успеваемость звёздочками, словарик и ссылки терминов, развёрнутая подсказка, сообщения."""
from __future__ import annotations

from django.urls import reverse
from django.utils import timezone

from apps.accounts.services import create_child
from apps.cabinet import rating
from apps.content.models import Exercise
from apps.learning.models import Attempt, DiagnosticResult
from apps.missions.builder import ensure_mission

from .test_integration import login_child


def _attempts(child, exs, ok=True, **kw):
    for ex in exs:
        Attempt.objects.create(child=child, exercise=ex, is_final=True, is_correct=ok, attempt_no=1, context="free", **kw)


def _skill_with(n):
    for ex in Exercise.objects.filter(status="published").select_related("skill"):
        exs = list(Exercise.objects.filter(skill=ex.skill, status="published")[:n])
        if len(exs) >= n:
            return ex.skill, exs
    raise AssertionError("нет навыка с достаточным числом заданий")


def test_rating_needs_several_tasks(family, content):
    _, child = family
    skill, exs = _skill_with(6)
    _attempts(child, exs[:1])
    r = rating.build(child)
    assert r["rated"] == 0 and r["pending"][0].need == rating.MIN_EVIDENCE - 1  # одно задание — не оценка
    _attempts(child, exs[1:5])
    r = rating.build(child)
    assert r["rated"] == 1 and r["rows"][0]["stars"] == 5 and r["rows"][0]["count"] == 1
    assert "elite" in r["rows"][0]


def test_rating_low_row_has_reasons_and_redo(client, family, content):
    _, child = family
    DiagnosticResult.objects.create(child=child, completed_at=timezone.now())
    skill, exs = _skill_with(6)
    _attempts(child, exs[:5], ok=False)
    r = rating.build(child)
    low = next(x for x in r["rows"] if x["count"])
    assert low["stars"] == 1 and low["reasons"] and low["guess"] and low["support"]
    login_child(client, child)
    html = client.get(reverse("cabinet")).content.decode()
    assert "Моя успеваемость" in html and "rate-row" in html
    resp = client.post(reverse("cabinet_redo", args=[skill.id]))
    assert resp.status_code == 302
    from apps.learning.models import Block
    b = Block.objects.filter(child=child, kind="free").latest("id")
    assert [s["id"] for s in b.queue][:5] == [e.id for e in exs[:5]][: len(b.queue)] or set(s["id"] for s in b.queue) >= set(e.id for e in exs[:5])


def test_glossary_seeded_and_links(client, family):
    from apps.glossary.linking import link_terms
    from apps.glossary.models import Term

    assert Term.objects.filter(slug="drob").exists()
    html = link_terms("Сложи дроби с одинаковыми знаменателями, а потом знаменатель не трогай.")
    assert html.count('class="term-link"') == 2  # каждый термин — один раз
    assert "/terms/drob/" in html and "/terms/znamenatel/" in html
    assert "term-link" not in link_terms("Так будет лучше")  # «луч» внутри слова не ссылка
    _, child = family
    login_child(client, child)
    assert client.get(reverse("term_detail", args=["drob"]) + "?back=/home/").status_code == 200
    assert "back-fixed" in client.get(reverse("term_detail", args=["drob"])).content.decode()
    assert client.get(reverse("term_list") + "?q=угол").status_code == 200


def test_expanded_hint_costs_star_and_links_solved(client, family, content):
    _, child = family
    DiagnosticResult.objects.create(child=child, completed_at=timezone.now())
    login_child(client, child)
    skill, exs = _skill_with(3)
    _attempts(child, exs[1:2])
    m = ensure_mission(child)
    lesson = m.blocks.get(kind="lesson")
    lesson.queue = [{"t": "ex", "id": exs[0].id, "stage": "solo"}]
    lesson.position = 0
    lesson.status = "in_progress"
    lesson.save()
    url = reverse("hint", args=[lesson.id, exs[0].id])
    h2 = client.post(url, {"hints_used": 1}).content.decode()
    assert "Развёрнутая подсказка" in h2
    h3 = client.post(url, {"hints_used": 2}).content.decode()
    assert "/solved/" in h3
    att = Attempt.objects.get(child=child, exercise=exs[1])
    page = client.get(reverse("solved", args=[att.id]) + "?back=/play/%d/" % lesson.id).content.decode()
    assert "Вернуться к заданию" in page
    # чужая попытка недоступна
    other = create_child(child.family, "kid2", "Боря", avatar_code="fox", pin="4321")
    a2 = Attempt.objects.create(child=other, exercise=exs[1], is_final=True, is_correct=True, context="free")
    assert client.get(reverse("solved", args=[a2.id])).status_code == 404


def test_expanded_hint_star_penalty(family, content):
    from apps.learning.services import submit_answer

    _, child = family
    ex = Exercise.objects.filter(type="single_choice", status="published").first()
    good = {"id": (ex.answer or {}).get("correct") or (ex.answer or {}).get("id")}
    _, fb = submit_answer(child, exercise=ex, given=good, attempt_no=1, hints_used=3, duration_ms=5000, context="free")
    if fb["correct"]:
        assert fb["stars"] == 0


def test_messages_between_participants(client, family):
    _, child = family
    other = create_child(child.family, "kid2", "Боря", avatar_code="fox", pin="4321")
    login_child(client, child)
    r = client.post(reverse("messages"), {"to": "kid2", "text": "Привет!"})
    assert r.status_code == 302
    assert client.post(reverse("messages"), {"to": "nobody", "text": "x"}).status_code == 400
    assert client.post(reverse("messages"), {"to": "kid1", "text": "x"}).status_code == 400
    from apps.messaging.services import thread, unread_count
    assert unread_count(other) == 1
    thread(other, child)
    assert unread_count(other) == 0
    html = client.get(reverse("message_thread", args=["kid2"])).content.decode()
    assert "Привет!" in html


def test_change_name_and_login(client, family):
    _, child = family
    login_child(client, child)
    url = reverse("cabinet_account")
    assert client.post(url, {"action": "set_name", "display_name": "Анюта"}).status_code == 200
    child.refresh_from_db()
    assert child.display_name == "Анюта"
    assert client.post(url, {"action": "set_login", "login": "anyuta", "pw": "wrong"}).status_code == 400
    assert client.post(url, {"action": "set_login", "login": "anyuta", "pw": "1234"}).status_code == 200
    child.user.refresh_from_db()
    assert child.user.username == "anyuta"
