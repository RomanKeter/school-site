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
    for number in range(1, 5):
        response = client.post(url, {"answer": json.dumps({"value": 41}), "attempt_no": number})
        assert response.status_code == 200
        assert b'data-final="0"' in response.content
        assert "вынік — 42" not in response.content.decode()
    assert not Attempt.objects.filter(block=block, is_final=True).exists()
    response = client.post(url, {"answer": json.dumps({"value": 42}), "attempt_no": 5, "show_solution": 1})
    assert b'data-final="1"' in response.content
    assert "вынік — 42" in response.content.decode()
    assert Attempt.objects.filter(block=block, is_final=True, solution_shown=True, is_correct=False).count() == 1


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
