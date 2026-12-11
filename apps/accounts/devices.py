"""Долгий вход ребёнка с телефона: отзывный токен устройства (D-711).

Сырой токен только в httpOnly-cookie; в базе — SHA-256. Выдаётся при входе из
приложения (User-Agent содержит MasyaApp/ или заголовок X-Masya-App).
Родительский вход не затрагивается.
"""
from __future__ import annotations

import hashlib
import secrets

from django.conf import settings
from django.contrib.auth import login
from django.utils import timezone

from .models import ChildDevice

COOKIE = "masya_device"
APP_UA = "MasyaApp/"
MAX_DEVICES = 10
ROTATE_AFTER_DAYS = 7


def is_masya_app(request) -> bool:
    ua = request.META.get("HTTP_USER_AGENT") or ""
    hdr = (request.META.get("HTTP_X_MASYA_APP") or "").lower()
    return APP_UA in ua or hdr in ("1", "true", "yes")


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def _ua(request) -> str:
    return (request.META.get("HTTP_USER_AGENT") or "")[:200]


def _cookie_kwargs():
    return {
        "max_age": settings.CHILD_APP_SESSION_SECONDS,
        "httponly": True,
        "samesite": "Lax",
        "secure": getattr(settings, "USE_HTTPS", False),
        "path": "/",
    }


def issue_device(request, response, child) -> str:
    """Создаёт токен, кладёт его в cookie, старые лишние устройства удаляет. Возвращает сырой токен."""
    raw = secrets.token_urlsafe(32)
    ChildDevice.objects.create(child=child, token_hash=_hash(raw), user_agent=_ua(request))
    # Не больше MAX_DEVICES активных: самые старые по использованию уходят.
    keep = list(
        ChildDevice.objects.filter(child=child, revoked_at__isnull=True)
        .order_by("-last_used_at", "-id")
        .values_list("pk", flat=True)[:MAX_DEVICES]
    )
    (ChildDevice.objects.filter(child=child, revoked_at__isnull=True).exclude(pk__in=keep)
     .update(revoked_at=timezone.now()))
    response.set_cookie(COOKIE, raw, **_cookie_kwargs())
    return raw


def revoke_cookie(request, response) -> None:
    raw = request.COOKIES.get(COOKIE)
    if raw:
        ChildDevice.objects.filter(token_hash=_hash(raw), revoked_at__isnull=True).update(revoked_at=timezone.now())
    response.delete_cookie(COOKIE, path="/")


def revoke_all_for_child(child) -> int:
    """Отзыв всех устройств (смена PIN родителем или выход со всех телефонов)."""
    return ChildDevice.objects.filter(child=child, revoked_at__isnull=True).update(revoked_at=timezone.now())


def lookup(raw: str):
    if not raw or len(raw) > 128:
        return None
    try:
        dev = ChildDevice.objects.select_related("child__user").get(token_hash=_hash(raw), revoked_at__isnull=True)
    except ChildDevice.DoesNotExist:
        return None
    age = settings.CHILD_APP_SESSION_SECONDS
    if (timezone.now() - dev.created_at).total_seconds() > age:
        dev.revoked_at = timezone.now()
        dev.save(update_fields=["revoked_at"])
        return None
    return dev


def touch(dev, request) -> None:
    dev.last_used_at = timezone.now()
    dev.user_agent = _ua(request)
    dev.save(update_fields=["last_used_at", "user_agent"])


def should_rotate(dev) -> bool:
    return (timezone.now() - dev.created_at).days >= ROTATE_AFTER_DAYS


def authenticate_device(request):
    """Если сессии нет, а cookie жива — возвращает ребёнка (и, при необходимости, помечает токен к смене)."""
    raw = request.COOKIES.get(COOKIE)
    dev = lookup(raw)
    if not dev:
        return None
    touch(dev, request)
    request._masya_device = dev
    return dev.child


def login_from_device(request, child) -> None:
    login(request, child.user, backend="django.contrib.auth.backends.ModelBackend")
    request.session.set_expiry(settings.CHILD_APP_SESSION_SECONDS)


def apply_rotation(request, response) -> None:
    """Меняет токен, если он старше недели, и выставляет новую cookie."""
    dev = getattr(request, "_masya_device", None)
    if not dev or not should_rotate(dev):
        return
    if response.has_header("Set-Cookie") and COOKIE in response.cookies:
        return
    dev.revoked_at = timezone.now()
    dev.save(update_fields=["revoked_at"])
    issue_device(request, response, dev.child)
