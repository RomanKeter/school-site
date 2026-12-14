"""D-901..D-905: детский язык контента, кнопки «Понятнее»/«Подробнее», Феня на экране лимита и в отчёте."""
import datetime as dt
import json
import re
from pathlib import Path

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.ai.safety import has_harsh, has_stopword
from apps.content.management.commands.seed_demo import ALL_CONTENT_FILES
from apps.content.models import Skill

from .test_integration import login_child

BASE = Path(__file__).resolve().parent.parent / "content_samples"


def _skills():
    for name in ALL_CONTENT_FILES:
        data = json.loads((BASE / name).read_text(encoding="utf-8"))
        assert data["format_version"] == 1, name
        for it in data["units"] if "units" in data else [data]:
            for t in it.get("topics", []):
                for s in t.get("skills", []):
                    yield name, it["subject"], s


def _kid_texts(s):
    we = s.get("worked_example") or {}
    yield s.get("description", "")
    yield s.get("rule_card", "")
    yield we.get("hook", "")
    yield from we.get("steps", [])
    sim = we.get("simpler") or {}
    yield from (sim.get("analogy", ""), sim.get("cheat", ""), sim.get("trap", ""))
    for e in s.get("exercises", []):
        p = e.get("payload", {})
        yield p.get("explain", "") or ""
        for h in p.get("hints", []) or []:
            yield h.get("text", "")


def test_every_skill_has_kid_layer():
    n = 0
    for name, subj, s in _skills():
        n += 1
        we = s.get("worked_example") or {}
        assert s.get("description"), (name, s["key"])
        assert we.get("hook"), (name, s["key"])
        assert (we.get("simpler") or {}).get("analogy"), (name, s["key"])
        assert "deeper" in we and ((we["deeper"].get("rule") or we["deeper"].get("examples"))), (name, s["key"])
        # разметка: ключевое выделено
        assert re.search(r"==|\+\+|!!|\*\*", s["rule_card"]), (name, s["key"])
        # короткие строки: карточка «Главное» сканируется глазами
        assert all(len(line) <= 260 for line in s["rule_card"].split("\n")), (name, s["key"])
    assert n >= 190


def test_no_shaming_or_stop_words_in_kid_texts():
    for name, subj, s in _skills():
        for t in _kid_texts(s):
            assert not has_harsh(t), (name, s["key"], t)
            assert not has_stopword(t), (name, s["key"], t)


def test_single_choice_answers_valid_everywhere():
    for name, subj, s in _skills():
        for e in s.get("exercises", []):
            if e["type"] in ("single_choice", "fill_blank_choice", "audio_text_choice"):
                ids = {o["id"] for o in e["payload"]["options"]}
                assert e["answer"]["correct"] and set(e["answer"]["correct"]) <= ids, e["key"]
                assert len(ids) == len(e["payload"]["options"]), e["key"]


def test_unique_exercise_keys():
    seen = {}
    for name, subj, s in _skills():
        for e in s.get("exercises", []):
            assert seen.setdefault(e["key"], name) == name, e["key"]


def test_shared_skill_identical_across_files():
    """Навык из нескольких файлов: правило и объяснения одинаковые (иначе импорт перетрёт)."""
    by_key = {}
    for name, subj, s in _skills():
        sig = (s.get("description"), s.get("rule_card"), json.dumps(s.get("worked_example"), sort_keys=True, ensure_ascii=False))
        assert by_key.setdefault(s["key"], sig) == sig, s["key"]


@pytest.fixture
def all_content(db):
    call_command("import_all_content")


def test_import_all_content_creates_no_users(all_content):
    from apps.accounts.models import User

    assert User.objects.count() == 0
    for code in ("math", "en", "ru", "by", "cim"):
        assert Skill.objects.filter(topic__unit__subject__code=code).exists(), code


def test_explain_buttons_and_endpoints(client, family, all_content):
    _, child = family
    login_child(client, child)
    sk = Skill.objects.get(external_key="math.nat.round")
    r = client.get(reverse("explain", args=[sk.id, "simpler"]))
    body = r.content.decode()
    assert r.status_code == 200 and 'data-mode="simpler"' in body
    assert "голосование" in body and "Чит-код" in body and "Проверь себя" in body
    r = client.get(reverse("explain", args=[sk.id, "more"]))
    body = r.content.decode()
    assert r.status_code == 200 and 'data-mode="more"' in body and "Как в учебнике" in body
    assert body.count('class="xp-q"') == 3
    assert client.get(reverse("explain", args=[sk.id, "close"])).content == b""
    assert client.get(reverse("explain", args=[sk.id, "boom"])).status_code == 400


def test_explain_requires_child(client, all_content):
    sk = Skill.objects.first()
    r = client.get(reverse("explain", args=[sk.id, "simpler"]))
    assert r.status_code == 302


def test_worked_screen_has_hook_and_buttons(client, family, all_content):
    from django.template.loader import render_to_string

    sk = Skill.objects.get(external_key="ru.sy.base")

    class B:  # заглушка блока для шаблона
        id = 1

    html = render_to_string("child/worked.html", {"blk": B(), "skill": sk, "example": sk.worked_example})
    assert "kid-hook" in html and "Главное за 30 секунд" in html
    assert "💡 Понятнее" in html and "Объяснить подробнее" in html
    assert "Мася: коротко" in html


def test_limit_screen_has_fenya(client, family, settings):
    _, child = family
    login_child(client, child)
    from django.template.loader import render_to_string

    html = render_to_string("child/limit.html", {})
    assert "fenya" in html and "Это правило, а не наказание" in html
    assert not has_harsh(html)


def test_weekly_fenya_line_kind():
    from apps.reports.weekly import fenya_week_line

    for n in (0, 1, 3, 5, 7):
        line = fenya_week_line({"missions_done": n})
        assert line and not has_harsh(line)
    assert "5 из 7" in fenya_week_line({"missions_done": 5})


def test_parent_dashboard_has_fenya_sign(client, family):
    parent, _ = family
    client.login(username="parent1", password="VeryLongPass123")
    r = client.get(reverse("parent_dashboard"))
    assert r.status_code == 200
    assert "fenya-sign" in r.content.decode()
