"""Переходы между заданиями: верно → само дальше; неверно → «Дальше» + «Почему так?»; конец урока → сразу следующий блок."""
import json

from django.urls import reverse

from apps.content.models import Exercise
from apps.learning.models import Attempt, Block
from apps.learning.why import build_why
from apps.missions.builder import ensure_mission
from apps.rewards.models import StarTransaction
from tests.test_fenya import _ready


def _lesson(client, family, content, n=2):
    _, child = family
    _ready(client, child)
    m = ensure_mission(child)
    lesson = m.blocks.get(kind="lesson")
    exs = list(Exercise.objects.filter(skill=lesson.skill, type="single_choice")[:n])
    lesson.queue = [{"t": "ex", "id": e.id} for e in exs]
    lesson.save()
    return child, lesson, exs


def _post(client, lesson, ex, ans, **kw):
    data = {"answer": json.dumps(ans), "attempt_no": 1, "hints_used": 0, "duration_ms": 1000, **kw}
    return client.post(reverse("check_exercise", args=[lesson.id, ex.id]), data).content.decode()


def test_correct_answer_auto_advances(client, family, content):
    child, lesson, exs = _lesson(client, family, content)
    html = _post(client, lesson, exs[0], {"id": exs[0].answer["correct"][0]})
    assert 'class="fb ok"' in html and 'data-auto="1000"' in html
    assert 'data-auto="2500"' not in html
    assert f'href="/play/{lesson.id}/"' in html
    assert "data-why-btn" not in html
    assert "Понятнее" not in html and "Подробнее" not in html
    assert "fb-explain" not in html
    assert "class=\"btn next\"" not in html and "class='btn next'" not in html
    assert 'class="btn next"' not in html


def test_wrong_answer_is_final_with_two_buttons_and_why(client, family, content):
    child, lesson, exs = _lesson(client, family, content)
    ex = exs[0]
    wrong = next(o["id"] for o in ex.payload["options"] if o["id"] not in ex.answer["correct"])
    html = _post(client, lesson, ex, {"id": wrong})
    assert 'data-final="1"' in html and "data-auto" not in html
    assert "Дальше" in html and "data-why-btn" in html and 'id="why-box"' in html
    assert "Твой ответ" in html
    lesson.refresh_from_db()
    assert lesson.position == 1  # сразу перешли к следующему заданию
    # засчитано ровно один раз; повторная отправка не удваивает
    assert Attempt.objects.filter(exercise=ex, is_final=True).count() == 1
    _post(client, lesson, ex, {"id": wrong})
    assert Attempt.objects.filter(exercise=ex).count() == 1
    assert StarTransaction.objects.filter(child=child, source_type="attempt").count() == 1


def test_why_falls_back_to_hint_or_answer(db, content):
    ex = Exercise.objects.filter(type="single_choice").first()
    fb = {"correct_answer": "42", "solution_steps": [], "distractor": ""}
    ex.payload = {**ex.payload, "explain": "", "solution_steps": []}
    why = build_why(ex, fb, {"id": "zzz"})
    assert why["correct_answer"] == "42" and why["hint"]
    ex.payload = {**ex.payload, "explain": "Потому что так."}
    assert build_why(ex, fb, {})["explain"] == "Потому что так."
    assert build_why(ex, {**fb, "solution_steps": ["шаг"]}, {})["steps"] == ["шаг"]


def test_hint_still_only_on_press_and_level1_safe(client, family, content):
    child, lesson, exs = _lesson(client, family, content, 1)
    r = client.get(reverse("play_block", args=[lesson.id])).content.decode()
    assert 'id="hint-panel" aria-live="polite"></div>' in r
    assert "data-why-btn" not in r


def test_end_of_lesson_goes_straight_to_next_block(client, family, content):
    child, lesson, exs = _lesson(client, family, content, 1)
    pending = lesson.mission.blocks.exclude(pk=lesson.pk).exclude(status="done").order_by("order").first()
    assert pending is not None
    _post(client, lesson, exs[0], {"id": exs[0].answer["correct"][0]})
    r = client.get(reverse("play_block", args=[lesson.id]))
    assert r.status_code == 302 and r["Location"].startswith("/play/")



def test_correct_hides_explain_even_when_skill_has_worked_example(client, family, content):
    """Даже если у навыка есть «Понятнее»/«Подробнее» и в задании есть explain — после верного ответа их нет."""
    from apps.content.models import Skill
    child, lesson, exs = _lesson(client, family, content, 1)
    ex = exs[0]
    skill = ex.skill
    skill.worked_example = {**(skill.worked_example or {}), "deeper": {"title": "глубже"}, "simpler": {"title": "проще"}}
    skill.save(update_fields=["worked_example"])
    ex.payload = {**(ex.payload or {}), "explain": "Потому что так работает правило."}
    ex.save(update_fields=["payload"])
    html = _post(client, lesson, ex, {"id": ex.answer["correct"][0]})
    assert 'class="fb ok"' in html and 'data-auto="1000"' in html
    assert "Потому что так работает правило." not in html
    assert "Понятнее" not in html and "Подробнее" not in html
    assert "fb-explain" not in html and 'class="btn next"' not in html


def test_diagnostic_correct_has_no_buttons_wrong_has_why(client, family, content):
    _, child = family
    _ready(client, child)
    ex = Exercise.objects.filter(type="single_choice").first()
    b = Block.objects.create(child=child, kind="diagnostic", title="Знакомство",
                             queue=[{"t": "ex", "id": ex.id}, {"t": "ex", "id": ex.id}])
    html = _post(client, b, ex, {"id": ex.answer["correct"][0]})
    assert "Записал" in html and 'data-auto="1000"' in html
    assert "Понятнее" not in html and "Подробнее" not in html
    assert "data-why-btn" not in html and 'class="btn next"' not in html

    # новый блок: неверный ответ в диагностике — «Дальше» и «Почему так?»
    b2 = Block.objects.create(child=child, kind="diagnostic", title="Знакомство-2",
                              queue=[{"t": "ex", "id": ex.id}])
    wrong = next(o["id"] for o in ex.payload["options"] if o["id"] not in ex.answer["correct"])
    html = _post(client, b2, ex, {"id": wrong})
    assert "data-why-btn" in html and "Дальше" in html and 'class="btn next"' in html
    assert "Записал" not in html


def test_js_cache_bumped(client, family, content):
    _ready(client, family[1])
    assert "app.js?v=5" in client.get("/home/", follow=True).content.decode()
