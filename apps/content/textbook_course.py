"""Publish book exercises through the same skill and attempt models as other subjects."""
from django.db import transaction

from .models import Exercise, Skill, Subject, Topic, Unit
from .textbook_help import GUIDANCE, SOLVED, exercise_help

# Stable skill keys preserve progress when the same skill has a corresponding paragraph.
SKILL_KEYS = {
    1: [
        "math.nat.word_problems", "math.nat.read_write", None, None, None, "math.nat.coord_ray",
        "math.nat.round", "math.nat.add_sub", "math.nat.mul_div", "math.nat.power",
        "math.nat.div_remainder", "math.div.gcd", "math.div.signs_2_5_10", "math.primes.notion",
        "math.expr.value", "math.expr.variables", "math.eq.simple", "math.eq.formulas",
        "math.eq.word", "math.geom.angles",
    ],
    2: [
        "math.fr.notion", "math.fr.simplify", "math.fr.proper_mixed", "math.fr.compare_unlike",
        "math.fr.add_unlike", "math.fr.mixed_ops", "math.fr.multiply", "math.fr.divide", None,
        "math.fr.of_number", "math.geom.parallel", "math.geom.polygon", None, "math.geom.area",
        "math.geom.mean", "math.geom.charts", None, "math.geom.volume",
    ],
}

PREFIX = "math.book.2025."


@transaction.atomic
def publish_course(book):
    subject, _ = Subject.objects.get_or_create(
        code="math", defaults={"title": "Математика", "color_token": "math", "icon": "🔢", "order": 1},
    )
    units = {
        group["number"]: Unit.objects.update_or_create(
            external_key=f"{PREFIX}unit-{group['number']}",
            defaults={"title": group["title"], "subject": subject, "grade": 5,
                      "order": group["number"], "quarter": group["number"], "status": "published"},
        )[0]
        for group in book["chapters"]
    }
    installed_skills = []
    installed_exercises = []
    for order, lesson in enumerate(book["lessons"]):
        paragraph = lesson["paragraph"]
        if paragraph is None:
            continue
        key = lesson["key"]
        part = lesson["part"]
        ref = {"lesson": key, "part": part, "paragraph": paragraph}
        page_ref = f"Часть {part}, § {paragraph}, с. {lesson['range']}"
        topic, _ = Topic.objects.update_or_create(
            external_key=f"{PREFIX}{key}",
            defaults={"unit": units[lesson["chapter"]], "title": lesson["title"], "order": order,
                      "textbook_refs": [page_ref], "status": "published"},
        )
        hints = GUIDANCE[part][paragraph - 1]
        skill, _ = Skill.objects.update_or_create(
            external_key=SKILL_KEYS[part][paragraph - 1] or f"{PREFIX}skill-{key}",
            defaults={"topic": topic, "title": lesson["title"], "status": "published",
                      "rule_card": hints[0],
                      "worked_example": {"title": lesson["title"], "steps": [],
                                         "textbook": {**ref, "page": lesson["pages"][0]["number"],
                                                      "image": lesson["pages"][0]["image"]}}},
        )
        installed_skills.append(skill.pk)
        # The book order now controls lesson availability. Earlier prerequisites could
        # point to an archived skill and prevent a pupil from reaching this lesson.
        skill.prerequisites.clear()
        for task in lesson["exercises"]:
            solved = SOLVED.get(key, {}).get(task["number"])
            assistance = exercise_help(lesson, task)
            solution = assistance["solution"]
            payload = {
                "textbook": {**ref, "task": task["id"], "page": task["page"], "number": task["number"],
                             "image": task["image"], "continuation": task["continuation"],
                             "has_printed_answer": bool(task.get("printed_answer")), "has_solution": bool(solution)},
                "prompt": solved[0] if solved else task["text"],
                "hints": [{"level": n, "text": text} for n, text in enumerate(assistance["hints"], 1)],
                "solution_steps": solution,
            }
            typ = "notebook" if not solved else "fraction_input" if isinstance(solved[1], str) else "number_input"
            ex, _ = Exercise.objects.update_or_create(
                external_key=f"{PREFIX}{key}-n{task['number']}",
                defaults={"skill": skill, "type": typ, "payload": payload, "status": "published",
                          "difficulty": 1 if solved else 2, "answer": {"value": solved[1]} if solved else {},
                          "est_seconds": 55},
            )
            installed_exercises.append(ex.pk)

    # Old attempts keep their exercise IDs and the original question text.
    Skill.objects.filter(topic__unit__subject=subject, topic__unit__grade=5).exclude(
        pk__in=installed_skills
    ).update(status="archived")
    Exercise.objects.filter(skill__topic__unit__subject=subject, skill__topic__unit__grade=5).exclude(
        pk__in=installed_exercises
    ).update(status="archived")


def course_active() -> bool:
    """True, если курс математики по учебнику импортирован и опубликован (тогда старые файлы математики не нужны)."""
    from .math_textbook import catalog

    return bool(catalog()) and Skill.objects.filter(topic__external_key__startswith=PREFIX, status="published").exists()
