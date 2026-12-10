from django.http import FileResponse, Http404
from django.shortcuts import render
from django.views.decorators.http import require_POST

from apps.accounts.utils import child_required
from apps.learning.views import _gate

from .math_textbook import book_root, catalog, find_lesson
from .textbook_help import check_value, exercise_help
from .textbook_course import PREFIX
from .models import Skill


def _exercise(lesson, task_id):
    return next((task for task in lesson["exercises"] if task["id"] == task_id), None)


def _lesson_or_404(key):
    lesson = find_lesson(key)
    if not lesson:
        raise Http404
    return lesson


@child_required
def lesson(request, key):
    gated = _gate(request)
    if gated:
        return gated
    current = _lesson_or_404(key)
    book = catalog()
    position = next(i for i, item in enumerate(book["lessons"]) if item["key"] == key)
    following = book["lessons"][position + 1:position + 2]
    request.session["math_textbook_lesson"] = key
    return render(request, "child/textbook_lesson.html", {
        "lesson": current, "following": following[0] if following else None,
        "open_page": request.GET.get("page", str(current["pages"][0]["number"])),
        "skill": Skill.objects.filter(topic__external_key=PREFIX + key, status="published").first(),
    })


@child_required
def exercise(request, key, task_id):
    gated = _gate(request)
    if gated:
        return gated
    current = _lesson_or_404(key)
    task = _exercise(current, task_id)
    if task is None:
        raise Http404
    request.session["math_textbook_lesson"] = key
    request.session["math_textbook_task"] = [key, task_id]
    assistance = exercise_help(current, task)
    following = _exercise(current, task_id + 1)
    return render(request, "child/textbook_exercise.html", {
        "lesson": current, "task": task, "following": following, "has_solution": bool(assistance["solution"]),
        "question": assistance["question"],
    })


@child_required
@require_POST
def check(request, key, task_id):
    gated = _gate(request)
    if gated:
        return gated
    current = _lesson_or_404(key)
    task = _exercise(current, task_id)
    if task is None:
        raise Http404
    correct = check_value(current, task, request.POST.get("value", "")[:60])
    if correct is None:
        raise Http404
    return render(request, "child/textbook_check.html", {"correct": correct})


@child_required
@require_POST
def help_step(request, key, task_id, step):
    gated = _gate(request)
    if gated:
        return gated
    current = _lesson_or_404(key)
    task = _exercise(current, task_id)
    if task is None:
        raise Http404
    assistance = exercise_help(current, task)
    if step == "solution" and assistance["solution"]:
        return render(request, "child/textbook_help.html", {"solution": assistance["solution"]})
    if step == "answer" and task.get("printed_answer"):
        return render(request, "child/textbook_help.html", {"printed_answer": task["printed_answer"]})
    if step not in ("hint", "next-hint"):
        raise Http404
    return render(request, "child/textbook_help.html", {
        "lesson": current, "task": task, "hints": assistance["hints"][:1 if step == "hint" else 2],
    })


@child_required
def image(request, name):
    book = catalog()
    if not book:
        raise Http404
    try:
        stream = (book_root() / book["edition"] / f"{name}.png").open("rb")
    except FileNotFoundError as exc:
        raise Http404 from exc
    response = FileResponse(stream, content_type="image/png")
    response["Cache-Control"] = "private, max-age=3600"
    return response
