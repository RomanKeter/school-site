"""Рекомендации дизайнера: серия, приз, ИИ, домашка, похвала, стоп-слова."""
import datetime as dt
from pathlib import Path

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.accounts.services import create_child
from apps.ai import safety
from apps.homework import matching
from apps.learning.feedback import PHRASES, phrase
from apps.missions.models import DailyMission
from apps.rewards.models import Streak
from apps.rewards.prize import for_child as family_prize
from apps.rewards.stars import award as award_stars
from apps.rewards.streaks import on_mission_done, week_progress


def test_streak_shows_welcome_after_any_break(family):
    _, child = family
    d = dt.date(2026, 3, 3)  # вторник
    on_mission_done(child, d)
    on_mission_done(child, d + dt.timedelta(days=1))
    s, comeback = on_mission_done(child, d + dt.timedelta(days=4))  # пропуск без заморозки
    assert s.current == 1
    assert comeback
    assert s.welcome_date == d + dt.timedelta(days=4)


def test_week_progress_counts_done_missions(family):
    _, child = family
    today = dt.date(2026, 3, 8)
    for i, day in enumerate([today - dt.timedelta(days=k) for k in (6, 4, 2, 1, 0)]):
        DailyMission.objects.create(child=child, date=day, status="done")
    done, goal = week_progress(child, today)
    assert goal == 7
    assert done == 5


def test_family_prize_progress(family):
    _, child = family
    s = child.settings
    s.prize_title = "Поход в кино"
    s.prize_stars = 20
    s.save()
    today = dt.date(2026, 3, 8)
    award_stars(child, 12, "mission", "m1", today)
    p = family_prize(child)
    assert p["title"] == "Поход в кино"
    assert p["have"] == 12 and p["need"] == 20 and not p["done"]
    award_stars(child, 10, "mission", "m2", today)
    assert family_prize(child)["done"]


def test_parent_can_set_prize(client, family):
    parent, child = family
    client.force_login(parent.user)
    r = client.post(f"{reverse('parent_settings')}?child={child.pk}", {
        "daily_limit_min": 20,
        "break_every_min": 15,
        "srs_daily_limit": 15,
        "prize_title": "Выбираем фильм",
        "prize_stars": "40",
    })
    assert r.status_code == 302
    child.settings.refresh_from_db()
    assert child.settings.prize_title == "Выбираем фильм"
    assert child.settings.prize_stars == 40


def test_child_sees_freezes_week_and_prize(client, family):
    _, child = family
    Streak.objects.update_or_create(child=child, defaults={"current": 3, "best": 3, "freezes_available": 2})
    child.settings.prize_title = "Пикник"
    child.settings.prize_stars = 100
    child.settings.save()
    from tests.test_integration import login_child
    login_child(client, child)
    html = client.get(reverse("home")).content.decode()
    assert "Заморозок: 2" in html
    assert "из 7" in html
    assert "Пикник" in html
    assert "0 из 100" in html
    rewards = client.get(reverse("rewards")).content.decode()
    assert "Заморозок: 2" in rewards
    # шапка
    assert "❄ 2" in html


def test_safety_allows_school_health_topics():
    assert not safety.has_stopword("что такое кровь и кровеносная система")
    assert not safety.has_stopword("как сохранить здоровье")
    assert not safety.has_stopword("первая помощь при кровотечении из носа")
    assert safety.has_stopword("расскажи страшилку")
    assert safety.has_stopword("где купить сигареты")
    assert safety.has_stopword("как совершить самоубийство")


def test_praise_is_specific():
    first = PHRASES["correct_first"]
    assert "Отлично!" not in first
    assert any("способ" in p or "внимательно" in p or "своим ходом" in p or "без подсказки" in p for p in first)
    retry = PHRASES["correct_retry"]
    assert any("нашла ошибку" in p or "проверила" in p for p in retry)
    assert phrase("correct_first") in first


def test_homework_includes_belarusian(db, client, family):
    base = Path(__file__).resolve().parent.parent / "content_samples"
    call_command("import_content", str(base / "by_lexis.json"), update=True)
    call_command("seed_homework")
    found = matching.search("синонимы и антонимы", "by")
    assert found and found[0]["subject"] == "by"
    _, child = family
    from tests.test_integration import login_child
    login_child(client, child)
    html = client.get(reverse("homework")).content.decode()
    assert "Белорусский язык" in html
    assert "Человек и мир" not in html  # контента предмета на этой ветке нет


def test_masya_ui_tells_that_parents_see_chat(client, family, content):
    from apps.ai.models import AISettings
    from apps.content.models import Exercise
    from apps.learning.models import Block
    from tests.test_integration import login_child

    _, child = family
    AISettings.objects.update_or_create(child=child, defaults={"enabled": True})
    login_child(client, child)
    ex = Exercise.objects.filter(status="published").first()
    blk = Block.objects.create(child=child, kind="lesson", title="t", skill=ex.skill, queue=[{"t": "ex", "id": ex.id}])
    html = client.get(reverse("play_block", args=[blk.id])).content.decode()
    assert "Мама и папа могут видеть этот разговор." in html


def test_ai_stays_off_by_default(family):
    from apps.ai.limits import settings_for
    _, child = family
    s = settings_for(child)
    assert s.enabled is False
    assert s.teach_enabled is False
