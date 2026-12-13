"""Вход ребёнка без родителя (D-1200): логин, привязанная почта или телефон + пароль (у старых профилей — PIN).

Один и тот же код у сайта (/start/) и приложения (/api/app/login/). Защита от перебора: 5 неверных попыток
на профиль — пауза 5 минут (общий с прежним PIN-входом счётчик pinfail:<id>), плюс лимит неверных попыток
с одного адреса.
"""
from __future__ import annotations

import re

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

LOGIN_RE = re.compile(r"^[a-z][a-z0-9._-]{2,29}$")
IP_MAX_FAILS = 30
IP_LOCK_SECONDS = 10 * 60


class ContactError(ValueError):
    pass


def normalize_email(raw: str) -> str:
    e = (raw or "").strip().lower()
    if not e:
        raise ContactError("Напиши адрес почты.")
    if len(e) > 254:
        raise ContactError("Слишком длинный адрес почты.")
    try:
        validate_email(e)
    except ValidationError:
        raise ContactError("Похоже, в адресе почты ошибка. Пример: name@mail.ru")
    return e


def normalize_phone(raw: str) -> str:
    """Телефон → международный вид «+цифры». Понимает белорусские 80XX…, российские 8 9XX…, 375…, +…"""
    s = (raw or "").strip()
    if not s:
        raise ContactError("Напиши номер телефона.")
    if re.search(r"[^\d+\-\s().]", s) or s.count("+") > 1 or ("+" in s and not s.startswith("+")):
        raise ContactError("В номере могут быть только цифры, пробелы, скобки, дефисы и «+» в начале.")
    digits = re.sub(r"\D", "", s)
    if s.startswith("+"):
        pass
    elif len(digits) == 11 and digits.startswith("80"):      # Беларусь: 8 029 123-45-67
        digits = "375" + digits[2:]
    elif len(digits) == 11 and digits.startswith("8"):       # Россия: 8 912 345-67-89
        digits = "7" + digits[1:]
    elif len(digits) == 9 and digits[:2] in ("25", "29", "33", "44", "17"):  # Беларусь без кода: 29 123-45-67
        digits = "375" + digits
    if not (8 <= len(digits) <= 15) or digits.startswith("0"):
        raise ContactError("Проверь номер: нужен полный номер с кодом страны, например +375 29 123-45-67.")
    return "+" + digits


def looks_like_phone(s: str) -> bool:
    return bool(re.fullmatch(r"\+?[\d\s\-().]{7,}", (s or "").strip()))


def find_child(identifier: str):
    """Профиль ребёнка по логину, почте или телефону (только активные). None — не нашли."""
    from .models import ChildProfile

    ident = (identifier or "").strip()
    if not ident or len(ident) > 254:
        return None
    qs = ChildProfile.objects.select_related("user").filter(user__is_active=True, user__role="child")
    if "@" in ident:
        return qs.filter(email__iexact=ident).first()
    c = qs.filter(user__username__iexact=ident).first()
    if c:
        return c
    if looks_like_phone(ident):
        try:
            return qs.filter(phone=normalize_phone(ident)).first()
        except ContactError:
            return None
    return None


def _ip(request) -> str:
    return (request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR") or "?")[:64]


def authenticate_child(request, identifier: str, password: str):
    """→ (child, None) или (None, (текст ошибки, http-код))."""
    max_fails = getattr(settings, "CHILD_LOGIN_MAX_FAILS", 5)
    lock_s = getattr(settings, "CHILD_LOGIN_LOCK_SECONDS", 300)
    ip_key = f"childlogin:ipfail:{_ip(request)}"
    if cache.get(ip_key, 0) >= IP_MAX_FAILS:
        return None, ("Слишком много неудачных попыток. Подожди 10 минут.", 429)
    if not (identifier or "").strip() or not password:
        return None, ("Напиши логин и пароль.", 400)
    child = find_child(identifier)
    if child is not None:
        lock_key = f"pinfail:{child.pk}"
        fails = cache.get(lock_key, 0)
        if fails >= max_fails:
            return None, ("Слишком много попыток. Подожди 5 минут и попробуй снова.", 429)
        if child.check_secret(password):
            cache.delete(lock_key)
            return child, None
        cache.set(lock_key, fails + 1, lock_s)
    cache.set(ip_key, cache.get(ip_key, 0) + 1, IP_LOCK_SECONDS)
    return None, ("Неверный логин или пароль.", 403)


def check_contact_free(field: str, value: str, child) -> None:
    from .models import ChildProfile

    qs = ChildProfile.objects.exclude(pk=child.pk)
    if field == "email" and qs.filter(email__iexact=value).exists():
        raise ContactError("Эта почта уже привязана к другому аккаунту.")
    if field == "phone" and qs.filter(phone=value).exists():
        raise ContactError("Этот телефон уже привязан к другому аккаунту.")


def set_contact(child, field: str, raw: str) -> str:
    """Привязать/изменить почту или телефон. Возвращает сохранённое (нормализованное) значение."""
    from django.db import IntegrityError, transaction

    if field not in ("email", "phone"):
        raise ContactError("Неизвестное поле.")
    value = normalize_email(raw) if field == "email" else normalize_phone(raw)
    check_contact_free(field, value, child)
    setattr(child, field, value)
    try:
        with transaction.atomic():
            child.save(update_fields=[field])
    except IntegrityError:
        raise ContactError("Это уже привязано к другому аккаунту.")
    return value


def clear_contact(child, field: str) -> None:
    if field not in ("email", "phone"):
        raise ContactError("Неизвестное поле.")
    setattr(child, field, None)
    child.save(update_fields=[field])


def change_password(child, old: str, new: str, new2: str | None = None) -> None:
    from django.contrib.auth import password_validation

    if not child.check_secret(old):
        raise ContactError("Старый пароль не подходит.")
    if new2 is not None and new != new2:
        raise ContactError("Новые пароли не совпадают.")
    if len(new or "") < 4:
        raise ContactError("Новый пароль слишком короткий — нужно минимум 4 символа.")
    if len(new) > 128:
        raise ContactError("Слишком длинный пароль.")
    try:
        password_validation.validate_password(new, child.user)
    except ValidationError:
        raise ContactError("Новый пароль слишком короткий — нужно минимум 4 символа.")
    child.set_secret(new)


def validate_login(raw: str) -> str:
    from .models import User

    u = (raw or "").strip().lower()
    if len(u) < 3:
        raise ContactError("Логин слишком короткий — минимум 3 символа.")
    if len(u) > 30:
        raise ContactError("Логин слишком длинный — максимум 30 символов.")
    if not LOGIN_RE.match(u):
        raise ContactError("Логин: латинские буквы, цифры и . _ - , начинается с буквы, без пробелов.")
    if User.objects.filter(username__iexact=u).exists():
        raise ContactError("Такой логин уже занят. Придумай другой.")
    return u
