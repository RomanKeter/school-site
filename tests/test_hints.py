"""Подсказки: не открыты заранее, по одной, 1-й уровень не выдаёт ответ."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from django.urls import reverse
from django.utils import timezone

from apps.content.models import Exercise
from apps.learning.hints import hint_for_level, hint_ladder, hint_reveals_answer
from apps.learning.models import DiagnosticResult
from apps.missions.builder import ensure_mission

from .test_integration import login_child

SAMPLES = Path(__file__).resolve().parent.parent / "content_samples"


def _ready(client, child):
    DiagnosticResult.objects.create(child=child, completed_at=timezone.now())
    login_child(client, child)


def _fake(payload, answer, subj="en"):
    subj_obj = SimpleNamespace(code=subj)
    skill = SimpleNamespace(topic=SimpleNamespace(unit=SimpleNamespace(subject=subj_obj)))
    return SimpleNamespace(payload=payload, answer=answer, skill=skill)


def test_hint_reveals_answer_catches_was():
    ex = _fake(
        {"prompt": "I ___ at home (дома) in June (июнь).", "options": [
            {"id": "a", "text": "was"}, {"id": "b", "text": "were"}, {"id": "c", "text": "am"}
        ], "hints": [{"level": 1, "text": "++I (я) в прошлом++ — was (был)."}]},
        {"correct": ["a"]},
        "en",
    )
    assert hint_reveals_answer("++I (я) в прошлом++ — was (был).", ex)
    assert not hint_reveals_answer("Посмотри на подлежащее и на время.", ex)


def test_ladder_holds_answer_until_last_level():
    ex = _fake(
        {"prompt": "I ___ at home.", "options": [
            {"id": "a", "text": "was"}, {"id": "b", "text": "were"}
        ], "hints": [{"level": 1, "text": "I (я) в прошлом — was (был)."}]},
        {"correct": ["a"]},
        "en",
    )
    ladder = hint_ladder(ex)
    assert len(ladder) == 3
    assert not hint_reveals_answer(ladder[0], ex)
    assert not hint_reveals_answer(ladder[1], ex)
    assert "was" in ladder[2].lower()
    t1, lv, total, last = hint_for_level(ex, 1)
    assert lv == 1 and total == 3 and not last and t1 == ladder[0]
    t3, lv, total, last = hint_for_level(ex, 3)
    assert last and "was" in t3.lower()
    t4, lv, total, last = hint_for_level(ex, 4)
    assert last and "Больше подсказок нет" in t4
    # без повторов
    assert len({t.lower() for t in ladder}) == 3


def test_single_letter_answer_leaks_only_when_marked():
    ex = _fake(
        {"prompt": "вставь букву", "hints": [{"level": 1, "text": "здесь пишется ++и++."}]},
        {"value": "и"},
        "ru",
    )
    assert hint_reveals_answer("здесь пишется ++и++.", ex)
    assert not hint_reveals_answer("Вспомни правило этой темы. Найди нужную букву.", ex)


def test_ladder_keeps_safe_author_hint_as_level_one():
    ex = _fake(
        {"prompt": "Выбери среду.", "options": [
            {"id": "a", "text": "луг"}, {"id": "b", "text": "лес"}
        ], "hints": [{"level": 1, "text": "Вспомни, где живёт это растение."}]},
        {"correct": ["a"]},
        "cim",
    )
    assert hint_ladder(ex)[0] == "Вспомни, где живёт это растение."


def test_guided_page_hides_hint_until_child_asks(client, family, content):
    _, child = family
    _ready(client, child)
    ex = Exercise.objects.get(external_key="en.gr.ww.ex1")
    m = ensure_mission(child)
    lesson = m.blocks.get(kind="lesson")
    lesson.queue = [{"t": "ex", "id": ex.id, "stage": "guided"}]
    lesson.status = "in_progress"
    lesson.position = 0
    lesson.save()
    html = client.get(reverse("play_block", args=[lesson.id])).content.decode()
    assert "Попробуем вместе" in html
    assert "Подсказка-помощник" not in html
    assert "was (был)" not in html
    assert 'data-hints="0"' in html
    assert "I ___ at home" in html or "I ? at home" in html or "at home" in html
    # в разметке страницы нет текста авторской подсказки
    assert "в прошлом" not in html


def test_hint_button_one_at_a_time_and_level1_no_answer(client, family, content):
    _, child = family
    _ready(client, child)
    ex = Exercise.objects.get(external_key="en.gr.ww.ex1")
    m = ensure_mission(child)
    lesson = m.blocks.get(kind="lesson")
    lesson.queue = [{"t": "ex", "id": ex.id, "stage": "guided"}]
    lesson.status = "in_progress"
    lesson.position = 0
    lesson.save()
    url = reverse("hint", args=[lesson.id, ex.id])
    h1 = client.post(url, {"hints_used": 0}).content.decode()
    assert "Подсказка 1 из" in h1
    assert "Подсказка 2 из" not in h1
    assert "was" not in h1.lower()
    assert "был)" not in h1 and "был." not in h1
    h2 = client.post(url, {"hints_used": 1}).content.decode()
    assert "Подсказка 2" in h2
    assert "Развёрнутая подсказка" in h2  # ТЗ: третья открывается изнутри второй
    assert "was" not in h2.lower()
    assert h2 != h1
    h3 = client.post(url, {"hints_used": 2}).content.decode()
    assert "Развёрнутая подсказка" in h3 and "Подсказка 3" not in h3  # третья не нумеруется
    assert 'data-last="1"' in h3
    h4 = client.post(url, {"hints_used": 3}).content.decode()
    assert "Больше подсказок нет" in h4
    assert "Подсказка-помощник" not in h1 + h2 + h3


def test_solo_and_review_also_start_without_open_hint(client, family, content):
    _, child = family
    _ready(client, child)
    ex = Exercise.objects.filter(type="single_choice", skill__topic__unit__subject__code="math").first()
    m = ensure_mission(child)
    lesson = m.blocks.get(kind="lesson")
    for stage in ("solo", "review", "guided"):
        lesson.queue = [{"t": "ex", "id": ex.id, "stage": stage}]
        lesson.status = "in_progress"
        lesson.position = 0
        lesson.save()
        html = client.get(reverse("play_block", args=[lesson.id])).content.decode()
        assert "Подсказка-помощник" not in html
        assert 'data-hints="0"' in html
        # текст авторской подсказки не торчит на странице до запроса
        hint0 = ((ex.payload or {}).get("hints") or [{}])[0].get("text") or ""
        if hint0 and hint0[:20] not in (ex.payload or {}).get("prompt", ""):
            assert hint0 not in html


def test_level1_never_reveals_answer_in_sample_files():
    """Все предметы и типы из исходных JSON: первый уровень лестницы без готового ответа."""
    seen = 0
    leaks = []
    for f in sorted(SAMPLES.glob("*.json")):
        try:
            data = json.loads(f.read_text())
        except Exception:
            continue

        def walk(o, subj=""):
            nonlocal seen
            if isinstance(o, dict):
                if "subject" in o and isinstance(o["subject"], str):
                    subj = o["subject"]
                if "payload" in o and "type" in o and "answer" in o:
                    ex = _fake(o.get("payload") or {}, o.get("answer") or {}, subj or (o.get("key") or "ru").split(".")[0])
                    seen += 1
                    t, _, _, _ = hint_for_level(ex, 1)
                    if hint_reveals_answer(t, ex):
                        leaks.append((o.get("key"), t[:120]))
                for v in o.values():
                    walk(v, subj)
            elif isinstance(o, list):
                for v in o:
                    walk(v, subj)

        walk(data)
    assert seen >= 2000, seen
    assert leaks == []
