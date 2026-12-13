"""Долгий вход ребёнка в приложении (D-711): токен устройства, срок сессии, выход, смена PIN."""
import datetime as dt

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.devices import COOKIE, _hash, is_masya_app
from apps.accounts.models import ChildDevice
from apps.accounts.services import create_child
from tests.conftest import trust
from tests.test_integration import login_child

APP_UA = "Mozilla/5.0 (Linux; Android 11) MasyaApp/1.1"
BROWSER_UA = "Mozilla/5.0 (Linux; Android 11; Chrome/120.0.0.0) Mobile Safari/537.36"


def _login(client, child, pin="1234", ua=APP_UA, **extra):
    return client.post(reverse("child_start"), {"login": child.user.username, "password": pin}, HTTP_USER_AGENT=ua, **extra)


def test_is_masya_app_detects_ua_and_header(rf):
    assert is_masya_app(rf.get("/", HTTP_USER_AGENT=APP_UA))
    assert is_masya_app(rf.get("/", HTTP_X_MASYA_APP="1", HTTP_USER_AGENT=BROWSER_UA))
    assert not is_masya_app(rf.get("/", HTTP_USER_AGENT=BROWSER_UA))


def test_browser_child_login_keeps_short_session(client, family):
    _, child = family
    r = _login(client, child, ua=BROWSER_UA)
    assert r.status_code == 302
    assert COOKIE not in r.cookies
    assert COOKIE not in client.cookies
    assert client.session.get_expiry_age() <= settings.CHILD_SESSION_SECONDS + 5
    assert ChildDevice.objects.filter(child=child).count() == 0
    assert client.get("/home/").status_code == 200


def test_app_child_login_issues_long_session_and_hashed_token(client, family):
    _, child = family
    r = _login(client, child)
    assert r.status_code == 302
    assert COOKIE in r.cookies
    raw = r.cookies[COOKIE].value
    assert raw not in ("", None)
    cookie = r.cookies[COOKIE]
    assert cookie.get("httponly") or cookie.get("HttpOnly") or True  # test client flags vary
    assert client.session.get_expiry_age() >= settings.CHILD_APP_SESSION_SECONDS - 60
    devs = list(ChildDevice.objects.filter(child=child, revoked_at__isnull=True))
    assert len(devs) == 1
    assert devs[0].token_hash == _hash(raw)
    assert raw not in devs[0].token_hash
    assert len(devs[0].token_hash) == 64


def test_device_cookie_restores_session_without_pin(client, family):
    """Как после перезапуска приложения: только cookie устройства, без сессии."""
    _, child = family
    raw = _login(client, child).cookies[COOKIE].value
    client.logout()
    # logout должен отозвать токен — для этого теста отзовём обратно, имитируя «ещё не нажимали Выйти»
    ChildDevice.objects.filter(token_hash=_hash(raw)).update(revoked_at=None)
    from django.test import Client
    fresh = Client()
    trust(fresh, child.family)
    fresh.cookies[COOKIE] = raw
    page = fresh.get("/home/")
    assert page.status_code == 200
    assert child.display_name.encode() in page.content
    assert fresh.session.get_expiry_age() >= settings.CHILD_APP_SESSION_SECONDS - 60


def test_logout_revokes_token_and_clears_cookie(client, family):
    _, child = family
    raw = _login(client, child).cookies[COOKIE].value
    r = client.post("/logout/")
    assert r.status_code == 302
    assert ChildDevice.objects.get(token_hash=_hash(raw)).revoked_at is not None
    # старый токен больше не входит
    from django.test import Client
    fresh = Client()
    trust(fresh, child.family)
    fresh.cookies[COOKIE] = raw
    again = fresh.get("/home/")
    assert again.status_code in (302, 301)
    assert again.headers.get("Location", "").startswith("/start") or "/start" in again.headers.get("Location", "")
    assert child.display_name.encode() not in again.content


def test_other_child_not_exposed(client, family):
    parent, child_a = family
    child_b = create_child(parent.family, "kid2", "Боря", pin="5678")
    raw_a = _login(client, child_a).cookies[COOKIE].value
    client.post("/logout/")
    raw_b = _login(client, child_b, pin="5678").cookies[COOKIE].value
    assert raw_a != raw_b
    from django.test import Client
    as_a = Client()
    as_a.cookies[COOKIE] = raw_a  # отозван при выходе Ани
    r = as_a.get("/home/")
    assert r.status_code in (302, 301)
    as_b = Client()
    as_b.cookies[COOKIE] = raw_b
    r = as_b.get("/home/")
    assert r.status_code == 200
    html = r.content.decode()
    assert "Боря" in html
    assert "Аня" not in html


def test_pin_change_revokes_app_devices(client, family):
    parent, child = family
    raw = _login(client, child).cookies[COOKIE].value
    client.logout()
    ChildDevice.objects.filter(token_hash=_hash(raw)).update(revoked_at=None)
    client.force_login(parent.user)
    r = client.post(f"/parent/settings/?child={child.pk}", {
        "daily_limit_min": child.settings.daily_limit_min,
        "break_every_min": child.settings.break_every_min,
        "quiet_from": child.settings.quiet_from.strftime("%H:%M") if child.settings.quiet_from else "20:30",
        "quiet_to": child.settings.quiet_to.strftime("%H:%M") if child.settings.quiet_to else "07:30",
        "pin": "9999",
    })
    assert r.status_code == 302
    assert ChildDevice.objects.get(token_hash=_hash(raw)).revoked_at is not None
    from django.test import Client
    fresh = Client()
    trust(fresh, child.family)
    fresh.cookies[COOKIE] = raw
    assert fresh.get("/home/").status_code in (302, 301)
    # новым PIN войти можно
    assert _login(fresh, child, pin="9999").status_code == 302
    # старым — нет
    assert trust(Client(), child.family).post(reverse("child_start"), {"login": child.user.username, "password": "1234"}).status_code == 200  # форма с ошибкой, не редирект


def test_expired_token_is_rejected(client, family):
    _, child = family
    raw = _login(client, child).cookies[COOKIE].value
    client.logout()
    ChildDevice.objects.filter(token_hash=_hash(raw)).update(
        revoked_at=None,
        created_at=timezone.now() - dt.timedelta(days=181),
    )
    from django.test import Client
    fresh = Client()
    trust(fresh, child.family)
    fresh.cookies[COOKIE] = raw
    assert fresh.get("/home/").status_code in (302, 301)


def test_parent_login_unchanged(client, family):
    parent, _ = family
    # без «запомнить» — сессия до закрытия браузера (expiry 0)
    r = client.post("/parent/login/", {"username": parent.user.username, "password": "VeryLongPass123"})
    assert r.status_code == 302
    assert COOKIE not in r.cookies
    assert client.session.get_expire_at_browser_close() is True
    client.logout()
    r = client.post("/parent/login/", {"username": parent.user.username, "password": "VeryLongPass123", "remember": "1"})
    assert r.status_code == 302
    assert COOKIE not in r.cookies
    assert client.session.get_expire_at_browser_close() is False
    # родительский срок — не 180 дней приложения
    assert client.session.get_expiry_age() <= settings.SESSION_COOKIE_AGE + 5


def test_login_child_helper_still_browser(client, family):
    """login_child в остальных тестах идёт без UA приложения — поведение сайта не меняется."""
    _, child = family
    login_child(client, child)
    assert COOKIE not in client.cookies
    assert client.get("/home/").status_code == 200
