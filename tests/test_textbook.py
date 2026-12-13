import json

from django.urls import reverse

from apps.content.models import Exercise
from apps.learning.models import Attempt, Block


def test_textbook_solution_is_only_shown_on_request(client, family, content):
    _, child = family
    client.force_login(child.user)
    skill = Exercise.objects.filter(skill__topic__unit__subject__code="math").first().skill
    exercise = Exercise.objects.create(
        skill=skill, external_key="math.test.solution", type="number_input", answer={"value": 42},
        payload={"prompt": "Знайдзі суму 18 + 24.", "textbook": {"lesson": "1-p1"},
                 "solution_steps": ["Дадаём аднолькавыя разрады, вынік — 42."]},
    )
    block = Block.objects.create(child=child, kind="lesson", skill=skill, queue=[{"t": "ex", "id": exercise.id}])
    url = reverse("check_exercise", args=(block.pk, exercise.pk))
    # Правило проекта: неверный ответ окончателен («Дальше» + «Почему так?»), но решение учебника
    # без запроса не показывается.
    response = client.post(url, {"answer": json.dumps({"value": 41}), "attempt_no": 1})
    assert response.status_code == 200
    assert b'data-final="1"' in response.content
    assert "вынік — 42" not in response.content.decode()
    block = Block.objects.create(child=child, kind="lesson", skill=skill, queue=[{"t": "ex", "id": exercise.id}])
    url = reverse("check_exercise", args=(block.pk, exercise.pk))
    response = client.post(url, {"answer": json.dumps({"value": 42}), "attempt_no": 1, "show_solution": 1})
    assert b'data-final="1"' in response.content
    assert "вынік — 42" in response.content.decode()
    assert Attempt.objects.filter(block=block, is_final=True, solution_shown=True, is_correct=False).count() == 1
    assert Attempt.objects.filter(is_final=True, solution_shown=False, is_correct=False).count() == 1


def test_notebook_can_move_forward_without_grading(client, family, content):
    _, child = family
    client.force_login(child.user)
    skill = Exercise.objects.filter(skill__topic__unit__subject__code="math").first().skill
    exercise = Exercise.objects.create(
        skill=skill, external_key="math.test.notebook", type="notebook", answer={},
        payload={"prompt": "Начарці адрэзак.", "textbook": {"lesson": "1-p4", "task": 1}},
    )
    block = Block.objects.create(child=child, kind="lesson", skill=skill, queue=[{"t": "ex", "id": exercise.id}])
    url = reverse("notebook_next", args=(block.pk, exercise.pk))
    assert client.post(reverse("check_exercise", args=(block.pk, exercise.pk))).status_code == 400
    assert client.post(url).status_code == 302
    assert client.post(url).status_code == 302
    block.refresh_from_db()
    assert (block.status, block.position) == ("done", 1)
    assert not Attempt.objects.filter(block=block).exists()


def test_math_map_shows_textbook_toc_and_search(client, family, content, settings, tmp_path):
    """Регресс: карта математики по учебнику не падает (map_view ждёт словарь, а не ответ)."""
    from apps.content.models import Skill, Subject, Topic, Unit
    from apps.content.textbook_course import PREFIX

    book = {
        "edition": "t-v1", "chapters": [{"number": 1, "title": "Натуральныя лікі"}],
        "lessons": [{"key": "1-p1", "title": "Як рашаць задачу", "part": 1, "chapter": 1, "paragraph": 1,
                     "range": "10–23", "pages": [{"number": 10, "image": "1-p1-page-10"}],
                     "exercises": [{"id": 1, "number": 7, "page": 16, "rubric": "Рашаем разам", "text": "7.",
                                    "image": "1-p1-task-1", "continuation": None, "title": "№ 7", "printed_answer": "1"}]}],
    }
    (tmp_path / "catalog.json").write_text(json.dumps(book, ensure_ascii=False), encoding="utf-8")
    settings.MATH_TEXTBOOK_ROOT = tmp_path
    subject = Subject.objects.get(code="math")
    unit = Unit.objects.create(subject=subject, grade=5, title="U", external_key=PREFIX + "unit-1", order=1, status="published")
    topic = Topic.objects.create(unit=unit, title="T", external_key=PREFIX + "1-p1", order=1, status="published")
    Skill.objects.create(topic=topic, title="S", external_key=PREFIX + "skill-1-p1", status="published")
    _, child = family
    client.force_login(child.user)
    response = client.get(reverse("map", args=["math"]))
    assert response.status_code == 200
    assert "Як рашаць задачу" in response.content.decode()
    found = client.get(reverse("map", args=["math"]) + "?part=1&number=7")
    assert found.status_code == 200 and "№ 7" in found.content.decode()
    assert client.get(reverse("map", args=["en"])).status_code == 200


def test_offline_library_contains_notebook_exercises(family, content):
    """Пакет уроков (сайт и APK) включает задания из учебника с картинкой, подсказками и решением."""
    from apps.learning.offline import build_library

    _, child = family
    skill = Exercise.objects.filter(skill__topic__unit__subject__code="math").first().skill
    Exercise.objects.create(
        skill=skill, external_key="math.test.nb-lib", type="notebook", answer={}, status="published",
        payload={"prompt": "Начарці адрэзак.", "hints": [{"level": 1, "text": "Лінейка"}], "solution_steps": ["Крок"],
                 "textbook": {"lesson": "1-p4", "task": 1, "image": "1-p4-task-1", "part": 1, "paragraph": 4, "page": 38, "number": 88}},
    )
    lib = build_library(child)
    found = [ex for s in lib["subjects"] for u in s["units"] for t in u["topics"] for k in t["skills"]
             for ex in k["exercises"] if ex["type"] == "notebook"]
    assert found and found[0]["payload"]["textbook"]["image"] == "1-p4-task-1"
    assert found[0]["payload"]["solution_steps"] == ["Крок"]
