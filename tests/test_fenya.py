"""Феня — директор: главная ребёнка (всегда), разбор после 3 попыток, конец миссии и знакомства."""
import json

from django.urls import reverse
from django.utils import timezone

from apps.content.models import Exercise
from apps.learning.models import DiagnosticResult
from apps.missions.builder import ensure_mission

from .test_integration import login_child


def _ready(client, child):
    DiagnosticResult.objects.create(child=child, completed_at=timezone.now())
    login_child(client, child)


def test_home_start_shows_fenya_with_real_steps(client, family, content):
    _, child = family
    _ready(client, child)
    m = ensure_mission(child)
    html = client.get(reverse("home")).content.decode()
    assert "img/fenya/portrait-cut.svg" in html and "Директор Феня" in html and "Фени" not in html
    assert "Миссия дня:" in html and "Начинаем." in html
    steps = html.split("Миссия дня:")[1].split("Начинаем.")[0]
    kinds = set(m.blocks.values_list("kind", flat=True))
    assert ("разминка" in steps) == ("warmup" in kinds)
    assert ("повторение" in steps) == ("review" in kinds)
    assert ("урок" in steps) == ("lesson" in kinds)
    assert ("5 английских слов" in steps) == ("words" in kinds)
    assert "сюрприз" not in steps.lower()
    assert "Начать миссию" in html
    assert "Привет! Я Мася" not in html


def test_home_in_progress_fenya_still_visible(client, family, content):
    _, child = family
    _ready(client, child)
    m = ensure_mission(child)
    m.status = "in_progress"
    m.save()
    html = client.get(reverse("home")).content.decode()
    assert "img/fenya/portrait-cut.svg" in html and "Миссия уже идёт" in html and "Продолжить миссию" in html


def test_home_done_fenya_closes_day(client, family, content):
    _, child = family
    _ready(client, child)
    m = ensure_mission(child)
    m.status = "done"
    m.save()
    html = client.get(reverse("home")).content.decode()
    assert "img/fenya/portrait-cut.svg" in html and "Сегодня достаточно" in html


def test_home_diagnostic_first_run_masya_teaches_fenya_visible(client, family, content):
    """Живой случай: у детей ещё не было знакомства — раньше Феню не было видно совсем."""
    _, child = family
    login_child(client, child)
    html = client.get(reverse("home")).content.decode()
    assert "Я Мася" in html
    assert "img/fenya/portrait-cut.svg" in html and "Директор Феня" in html and "Мася познакомится с тобой" in html


def test_diagnostic_end_shows_fenya(client, family, content):
    from django.template.loader import render_to_string
    _, child = family
    login_child(client, child)
    m = ensure_mission(child)
    diag = m.blocks.get(kind="diagnostic")
    html = render_to_string("child/celebrate.html", {"blk": diag, "awards": [], "reflect_options": []})
    assert "img/fenya/fullbody-cut.svg" in html and "Знакомство закончено" in html


def test_fenya_images_are_transparent_and_small():
    """Рисунки Фени — вырезанные из фона WebP с альфа-каналом (внутри SVG-обёртки), без кремовой подложки."""
    import base64
    import re
    from pathlib import Path
    from django.conf import settings
    d = Path(settings.BASE_DIR) / "static" / "img" / "fenya"
    for name in ("portrait-cut", "fullbody-cut"):
        f = d / f"{name}.svg"
        txt = f.read_text()
        assert f.stat().st_size < 150 * 1024
        raw = base64.b64decode(re.search(r"data:image/webp;base64,([^\"]+)", txt).group(1))
        # RIFF/WEBP + расширенный заголовок VP8X с флагом альфа-канала (0x10) — фон прозрачный
        assert raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" and raw[12:16] == b"VP8X"
        assert raw[20] & 0x10
        assert "jpeg" not in txt
    assert not (d / "portrait.svg").exists() and not (d / "fullbody.svg").exists()


def test_solution_after_third_attempt_shows_fenya_and_keeps_star(client, family, content):
    from apps.rewards.models import StarTransaction
    _, child = family
    _ready(client, child)
    m = ensure_mission(child)
    lesson = m.blocks.get(kind="lesson")
    ex = Exercise.objects.filter(skill=lesson.skill, type="single_choice").first()
    lesson.queue = [{"t": "ex", "id": ex.id}]
    lesson.save()
    url = reverse("check_exercise", args=[lesson.id, ex.id])
    wrong = next(o["id"] for o in ex.payload["options"] if o["id"] not in ex.answer["correct"])
    htmls = []
    for n in (1, 2, 3):
        htmls.append(client.post(url, {"answer": json.dumps({"id": wrong}), "attempt_no": n, "hints_used": 0, "duration_ms": 1000}).content.decode())
    assert "img/fenya/" not in htmls[0] and "img/fenya/" not in htmls[1]
    final = htmls[2]
    assert "img/fenya/portrait-cut.svg" in final and "Разберём по шагам" in final
    assert "за упорство" in final and "Повторим завтра" in final
    for bad in ("Неправильно", "Плохо", "плохо", "Неверно"):
        assert bad not in final
    assert StarTransaction.objects.filter(child=child, source_type="attempt").count() == 1


def test_no_fenya_on_correct_answer(client, family, content):
    _, child = family
    _ready(client, child)
    m = ensure_mission(child)
    lesson = m.blocks.get(kind="lesson")
    ex = Exercise.objects.filter(skill=lesson.skill, type="single_choice").first()
    lesson.queue = [{"t": "ex", "id": ex.id}]
    lesson.save()
    r = client.post(reverse("check_exercise", args=[lesson.id, ex.id]),
                    {"answer": json.dumps({"id": ex.answer["correct"][0]}), "attempt_no": 1, "hints_used": 0, "duration_ms": 1000})
    assert "img/fenya/" not in r.content.decode()


def test_end_of_mission_fenya_closes_day_masya_celebrates_reflect_kept(client, family, content):
    _, child = family
    _ready(client, child)
    m = ensure_mission(child)
    for b in m.blocks.exclude(kind="surprise"):
        b.status = "done"
        b.save()
    sur = m.blocks.get(kind="surprise")
    html = client.get(reverse("play_block", args=[sur.id])).content.decode()
    assert "img/fenya/fullbody-cut.svg" in html and "Миссия дня выполнена. Сегодня достаточно." in html
    assert "zubrik-party" in html and "Как тебе было?" in html


def test_lesson_celebration_has_no_fenya(client, family, content):
    from django.template.loader import render_to_string
    _, child = family
    _ready(client, child)
    m = ensure_mission(child)
    lesson = m.blocks.get(kind="lesson")
    html = render_to_string("child/celebrate.html", {"blk": lesson, "awards": [], "reflect_options": []})
    assert "img/fenya/" not in html
