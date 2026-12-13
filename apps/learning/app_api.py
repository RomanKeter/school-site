"""API автономного приложения для Android (v1.2, D-720).

Приложение работает полностью в телефоне (уроки и проверка ответов внутри APK) и обращается к серверу,
только когда ребёнок включил «Интернет» в приложении:
  POST /api/app/login/     — {login, password} → токен устройства (ChildDevice). login — логин, почта или телефон;
                             у старых профилей PIN работает как пароль (D-1200). Старый вид {family_token, child_id, pin} пока принимается;
  POST /api/app/signup/    — ребёнок регистрируется сам: {name, login, password, avatar_code} → токен (D-1200);
  GET/POST /api/app/account/ — логин/почта/телефон, привязка/отвязка почты и телефона, смена пароля;
  GET  /api/app/me/        — профиль, звёзды, серия, версия уроков;
  POST /api/app/sync/      — очередь ответов из телефона (идемпотентно по client_uuid);
  GET  /api/app/library/   — свежие уроки, если на сервере новее, чем в телефоне;
  POST /api/app/logout/    — отзыв токена.
Регистрация родителя и добавление ребёнка из приложения (register/add-child) отключены — отвечают «обнови приложение».

Авторизация — только заголовок «Authorization: Device <токен>», cookie не читаются,
поэтому CSRF-защита для этих адресов не нужна (csrf_exempt). Лимит запросов — на токен/адрес.
"""
from __future__ import annotations

import json

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from apps.accounts import devices
from apps.accounts.models import ChildProfile

from . import offline

MAX_ITEMS = 300
RATE_PER_MIN = 120
LOGIN_MAX_FAILS = getattr(settings, "CHILD_LOGIN_MAX_FAILS", 5)
LOGIN_LOCK_SECONDS = getattr(settings, "CHILD_LOGIN_LOCK_SECONDS", 300)


def _json(data, status=200):
    resp = JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False, "separators": (",", ":")})
    resp["Cache-Control"] = "no-store"
    return resp


def _ip(request) -> str:
    return (request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR") or "?")[:64]


def _rate_ok(key: str, limit: int = RATE_PER_MIN) -> bool:
    k = f"appapi:rate:{key}"
    if cache.add(k, 1, 60):
        return True
    try:
        n = cache.incr(k)
    except ValueError:
        cache.set(k, 1, 60)
        return True
    return n <= limit


def _token(request) -> str:
    h = request.META.get("HTTP_AUTHORIZATION") or ""
    if h.startswith("Device "):
        return h[7:].strip()
    return ""


def device_required(view):
    def wrapper(request, *a, **kw):
        raw = _token(request)
        if not _rate_ok("t:" + (devices._hash(raw)[:16] if raw else _ip(request))):
            return _json({"ok": False, "error": "слишком часто"}, 429)
        dev = devices.lookup(raw) if raw else None
        if not dev:
            return _json({"ok": False, "error": "нужен вход", "relogin": True}, 401)
        devices.touch(dev, request)
        request.app_device = dev
        request.child = dev.child
        return view(request, *a, **kw)
    wrapper.__name__ = view.__name__
    wrapper.__doc__ = view.__doc__
    return csrf_exempt(wrapper)


def _profile(child) -> dict:
    from apps.rewards.models import Streak
    from apps.rewards.stars import balance

    streak = Streak.objects.filter(child=child).first()
    return {
        "id": child.pk,
        "name": child.display_name,
        "grade": child.grade,
        "avatar_code": child.avatar_code,
        "sound_on": child.sound_on,
        "photo_url": child.avatar_image.url if child.avatar_image else "",
        "stars": balance(child),
        "streak": streak.current if streak else 0,
        "login": child.user.username,
        "email": child.email or "",
        "phone": child.phone or "",
        "known_topics": offline._known_topics_payload(child),  # «Знаю, пропустить» (см. known-topics/CONTRACT.md)
    }


def _body(request) -> dict:
    try:
        data = json.loads(request.body.decode() or "{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


PARENT_MAX_FAILS = 10  # неверных паролей родителя с одного IP (или на один логин) — пауза 10 минут
FAMILY_TOKEN_SALT = "masya-app-family-device"
FAMILY_TOKEN_DAYS = 400


def _pw_mark(user) -> str:
    # смена пароля родителя отзывает «семейное устройство» в приложении (как сессии Django)
    from django.utils.crypto import salted_hmac
    return salted_hmac(FAMILY_TOKEN_SALT, user.password).hexdigest()[:16]


def _family_token(parent_user) -> str:
    from django.core import signing
    fam = parent_user.parent_profile.family
    return signing.dumps({"f": fam.pk, "u": parent_user.pk, "h": _pw_mark(parent_user)}, salt=FAMILY_TOKEN_SALT)


def _family_from_token(raw):
    """Семья «семейного устройства»: телефон получил её после входа родителя в приложении."""
    from django.core import signing
    from apps.accounts.models import User
    try:
        d = signing.loads(str(raw or ""), salt=FAMILY_TOKEN_SALT, max_age=FAMILY_TOKEN_DAYS * 24 * 3600)
        u = User.objects.select_related("parent_profile__family").get(pk=int(d["u"]), is_active=True)
        fam = u.parent_profile.family
    except Exception:
        return None
    if fam.pk != d.get("f") or d.get("h") != _pw_mark(u):
        return None
    return fam


def _family_err():
    return _json({"ok": False, "error": "Нужно войти как родитель", "need_parent": True}, 401)


def _kids(fam):
    return [{"id": c.pk, "name": c.display_name, "avatar_code": c.avatar_code}
            for c in fam.children.filter(user__is_active=True).order_by("id")]


@csrf_exempt
@require_POST
def parent_login(request):
    """Родитель входит в приложении один раз: телефон становится устройством его семьи."""
    from django.contrib.auth import authenticate
    if not _rate_ok("plogin-ip:" + _ip(request), 20):
        return _json({"ok": False, "error": "слишком часто"}, 429)
    data = _body(request)
    username = str(data.get("username") or "").strip().lower()[:150]
    ip_key, u_key = f"appapi:pfail:ip:{_ip(request)}", f"appapi:pfail:u:{username}"
    if cache.get(ip_key, 0) >= PARENT_MAX_FAILS or cache.get(u_key, 0) >= PARENT_MAX_FAILS:
        return _json({"ok": False, "error": "Слишком много попыток. Подождите 10 минут.", "locked": True}, 429)
    from apps.accounts.models import User
    real = User.objects.filter(username__iexact=username).values_list("username", flat=True).first() or username
    user = authenticate(request, username=real, password=str(data.get("password") or ""))
    if user is None or not hasattr(user, "parent_profile"):
        cache.set(ip_key, cache.get(ip_key, 0) + 1, 600)
        cache.set(u_key, cache.get(u_key, 0) + 1, 600)
        return _json({"ok": False, "error": "Неверный логин или пароль"}, 403)
    cache.delete(u_key)
    fam = user.parent_profile.family
    return _json({"ok": True, "family_token": _family_token(user), "family": fam.name, "children": _kids(fam)})


@csrf_exempt
@require_POST
def children(request):
    if not _rate_ok("ip:" + _ip(request), 60):
        return _json({"ok": False, "error": "слишком часто"}, 429)
    fam = _family_from_token(_body(request).get("family_token"))
    if fam is None:
        return _family_err()
    return _json({"ok": True, "family": fam.name, "children": _kids(fam)})


@csrf_exempt
@require_POST
def login(request):
    if not _rate_ok("login-ip:" + _ip(request), 20):
        return _json({"ok": False, "error": "слишком часто"}, 429)
    data = _body(request)
    if "login" in data or "password" in data:
        # D-1200: логин (или почта/телефон) + пароль; у старых профилей PIN работает как пароль. Без родителя.
        from apps.accounts.identity import authenticate_child
        child, err = authenticate_child(request, str(data.get("login") or "")[:254], str(data.get("password") or "")[:128])
        if child is None:
            return _json({"ok": False, "error": err[0], "locked": err[1] == 429}, err[1])
        return _issue(request, child)
    # Старый вход приложения 1.4 (семейный токен + PIN) — пока все не обновятся.
    fam = _family_from_token(data.get("family_token"))
    if fam is None:
        return _family_err()
    try:
        child = fam.children.get(pk=int(data.get("child_id")), user__is_active=True)
    except (ChildProfile.DoesNotExist, TypeError, ValueError):
        return _json({"ok": False, "error": "нет такого профиля"}, 404)
    lock_key = f"pinfail:{child.pk}"  # общий с сайтом счётчик
    fails = cache.get(lock_key, 0)
    if fails >= LOGIN_MAX_FAILS:
        return _json({"ok": False, "error": "Слишком много попыток. Подожди 5 минут.", "locked": True}, 429)
    if not child.check_pin(str(data.get("pin") or "")):
        cache.set(lock_key, fails + 1, LOGIN_LOCK_SECONDS)
        return _json({"ok": False, "error": "Неверный PIN"}, 403)
    cache.delete(lock_key)
    return _issue(request, child)


def _issue(request, child, **extra):
    from django.http import HttpResponse
    # issue_device пишет cookie в ответ — берём временный ответ: приложению токен нужен в теле,
    # оно хранит его в своём закрытом хранилище и шлёт заголовком Authorization.
    raw = devices.issue_device(request, HttpResponse(), child)
    return _json({"ok": True, "token": raw, "child": _profile(child), "library_version": offline.library_version(), **extra})


@device_required
@require_GET
def me(request):
    return _json({"ok": True, "child": _profile(request.child), "library_version": offline.library_version()})


@device_required
@require_POST
def sync(request):
    data = _body(request)
    items = data.get("items")
    if not isinstance(items, list):
        return _json({"ok": False, "error": "items — список"}, 400)
    if len(items) > MAX_ITEMS:
        return _json({"ok": False, "error": f"не больше {MAX_ITEMS} за раз"}, 400)
    results = []
    for it in items:
        if not isinstance(it, dict):
            results.append({"ok": False, "error": "не объект"})
            continue
        try:
            kind = it.get("type") or it.get("kind") or ""
            if kind in ("known_topic", "known_skill", "known"):
                results.append(offline.sync_known_item(request.child, it))
            else:
                results.append(offline.sync_item(request.child, it, app=True))
        except Exception:  # одна битая запись не должна ронять всю пачку
            results.append({"ok": False, "error": "ошибка записи", "client_uuid": str(it.get("client_uuid") or "")})
    for it, r in zip(items, results):
        if isinstance(it, dict):
            r.setdefault("client_uuid", str(it.get("client_uuid") or ""))
    out = {"ok": all(r.get("ok") for r in results), "results": results}
    if isinstance(data.get("known_topics"), dict):
        try:
            kr = offline.apply_known_topics_sync(request.child, data["known_topics"])
        except Exception:
            kr = {"ok": False, "error": "ошибка записи"}
        if kr is not None:
            out["known_topics_sync"] = kr
            out["ok"] = out["ok"] and bool(kr.get("ok"))
    out["child"] = _profile(request.child)
    out["known_topics"] = out["child"]["known_topics"]
    return _json(out)


@device_required
@require_GET
def library(request):
    ver = offline.library_version()
    if request.GET.get("have") == ver:
        return _json({"ok": True, "same": True, "version": ver})
    lib = offline.build_library(request.child)
    lib.pop("assets", None)
    lib["ok"] = True
    return _json(lib)


@device_required
@require_POST
def logout(request):
    dev = request.app_device
    from django.utils import timezone
    dev.revoked_at = timezone.now()
    dev.save(update_fields=["revoked_at"])
    return _json({"ok": True})


@device_required
@require_POST
def avatar(request):
    """Аватар из приложения: {"avatar_code": "fox"} или {"image_base64": "..."} (JPEG/PNG, уже уменьшенный телефоном)."""
    import base64

    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.accounts.models import AVATARS
    from apps.cabinet.avatar import AvatarError, process_upload
    from apps.cabinet.views import _drop_old_file

    data = _body(request)
    child = request.child
    code = data.get("avatar_code")
    if code:
        if code not in {c for c, _, _ in AVATARS}:
            return _json({"ok": False, "error": "Такого зверька нет."}, 400)
        _drop_old_file(child)
        child.avatar_image = None
        child.avatar_code = code
        child.save(update_fields=["avatar_code", "avatar_image"])
        return _json({"ok": True, "child": _profile(child)})
    raw = data.get("image_base64") or ""
    if "," in raw[:100]:
        raw = raw.split(",", 1)[1]  # data:image/jpeg;base64,...
    try:
        blob = base64.b64decode(raw, validate=True)
    except (ValueError, TypeError):
        return _json({"ok": False, "error": "Не получилось прочитать фото."}, 400)
    if not blob:
        return _json({"ok": False, "error": "Выбери фото."}, 400)
    try:
        content = process_upload(SimpleUploadedFile("avatar.jpg", blob))
    except AvatarError as e:
        return _json({"ok": False, "error": str(e)}, 400)
    _drop_old_file(child)
    child.avatar_image.save(content.name, content, save=False)
    child.save(update_fields=["avatar_image"])
    return _json({"ok": True, "child": _profile(child)})


@device_required
@require_GET
def photo(request):
    """Своё фото-аватар ребёнка (загруженное на сайте) — чтобы показать его в приложении без интернета."""
    import base64

    child = request.child
    if not child.avatar_image:
        return _json({"ok": True, "data_url": ""})
    try:
        with child.avatar_image.open("rb") as f:
            blob = f.read(2 * 1024 * 1024)
    except OSError:
        return _json({"ok": True, "data_url": ""})
    return _json({"ok": True, "data_url": "data:image/jpeg;base64," + base64.b64encode(blob).decode()})


# ---------- Регистрация, новый ребёнок и «Забыл логин или пароль» прямо из приложения ----------

@csrf_exempt
@require_POST
def register(request):
    """Регистрация родителя из приложения 1.4 — отключена (D-1200): теперь ребёнок регистрируется сам (/api/app/signup/)."""
    return _json({"ok": False, "error": UPDATE_MSG, "need_update": True}, 400)


def _old_parent_register(request):
    from django.db import IntegrityError
    from apps.accounts.forms import ParentRegisterForm
    from apps.accounts.services import create_parent
    if not _rate_ok("reg-ip:" + _ip(request), 20):
        return _json({"ok": False, "error": "слишком часто"}, 429)
    key = f"reg:{_ip(request)}"  # тот же счётчик, что у регистрации на сайте: 10 в час с одного адреса
    if cache.get(key, 0) >= 10:
        return _json({"ok": False, "error": "Слишком много регистраций с этого устройства. Попробуйте позже."}, 429)
    data = _body(request)
    pw = str(data.get("password") or "")
    form = ParentRegisterForm({"username": data.get("username") or "", "email": data.get("email") or "",
                               "family_name": data.get("family_name") or "", "password1": pw,
                               "password2": str(data.get("password2", pw) or ""), "website": ""})
    if not form.is_valid():
        errors = {k: [str(e) for e in v] for k, v in form.errors.items()}
        first = next(iter(errors.values()))[0] if errors else "Проверьте поля."
        return _json({"ok": False, "error": first, "errors": errors}, 400)
    cd = form.cleaned_data
    try:
        parent = create_parent(cd["username"], cd["password1"], cd.get("email") or "", (cd.get("family_name") or "").strip() or None)
    except IntegrityError:
        return _json({"ok": False, "error": "Такой логин уже занят. Придумайте другой.", "errors": {"username": ["занят"]}}, 400)
    cache.set(key, cache.get(key, 0) + 1, 3600)
    return _json({"ok": True, "family_token": _family_token(parent.user), "username": parent.user.username,
                  "family": parent.family.name, "children": []})


@csrf_exempt
@require_POST
def add_child(request):
    """Добавление ребёнка родителем из приложения 1.4 — отключено (D-1200)."""
    return _json({"ok": False, "error": UPDATE_MSG, "need_update": True}, 400)


def _old_add_child(request):
    import re
    import secrets
    from apps.accounts.models import AVATARS, User
    from apps.accounts.services import child_username, create_child
    if not _rate_ok("addkid-ip:" + _ip(request), 20):
        return _json({"ok": False, "error": "слишком часто"}, 429)
    data = _body(request)
    fam = _family_from_token(data.get("family_token"))
    if fam is None:
        return _family_err()
    name = str(data.get("name") or "").strip()[:20]
    pin = str(data.get("pin") or "").strip()
    avatar = str(data.get("avatar_code") or "fox")
    try:
        grade = min(11, max(1, int(data.get("grade") or 5)))
    except (TypeError, ValueError):
        grade = 5
    if not name:
        return _json({"ok": False, "error": "Напишите имя ребёнка."}, 400)
    if not re.fullmatch(r"\d{4}", pin):
        return _json({"ok": False, "error": "PIN — ровно 4 цифры."}, 400)
    if avatar not in {c for c, _, _ in AVATARS}:
        avatar = "fox"
    if fam.children.count() >= 10:
        return _json({"ok": False, "error": "В семье может быть не больше 10 детей."}, 400)
    for _ in range(20):  # внутренний логин ребёнка: в приложении его вводить не нужно
        login = f"kid{secrets.randbelow(10**6):06d}"
        if not User.objects.filter(username=child_username(fam, login)).exists():
            break
    child = create_child(fam, login, name, avatar_code=avatar, grade=grade, pin=pin, scoped=True)
    return _json({"ok": True, "child": {"id": child.pk, "name": child.display_name, "avatar_code": child.avatar_code},
                  "children": _kids(fam)})


UPDATE_MSG = "Обнови приложение: теперь ребёнок регистрируется сам, без родителя. Включи интернет и нажми «Обновить»."


@csrf_exempt
@require_POST
def signup(request):
    """Ребёнок регистрируется в приложении сам (D-1200): имя, логин, пароль, аватар. Почта не нужна.
    Сразу выдаётся токен устройства — как после входа."""
    from django.db import IntegrityError
    from apps.accounts.forms import ChildRegisterForm
    from apps.accounts.services import register_child
    if not _rate_ok("reg-ip:" + _ip(request), 20):
        return _json({"ok": False, "error": "слишком часто"}, 429)
    key = f"reg:{_ip(request)}"  # тот же счётчик, что у регистрации на сайте: 10 в час с одного адреса
    if cache.get(key, 0) >= 10:
        return _json({"ok": False, "error": "Слишком много регистраций с этого устройства. Попробуй позже."}, 429)
    data = _body(request)
    pw = str(data.get("password") or "")
    form = ChildRegisterForm({"display_name": data.get("name") or "", "login": data.get("login") or "",
                              "password1": pw, "password2": str(data.get("password2", pw) or ""),
                              "avatar_code": data.get("avatar_code") or "fox", "website": ""})
    if not form.is_valid():
        errors = {k: [str(e) for e in v] for k, v in form.errors.items()}
        first = next(iter(errors.values()))[0] if errors else "Проверь поля."
        return _json({"ok": False, "error": first, "errors": errors}, 400)
    cd = form.cleaned_data
    try:
        child = register_child(cd["login"], cd["password1"], cd["display_name"], cd.get("avatar_code") or "fox")
    except IntegrityError:
        return _json({"ok": False, "error": "Такой логин уже занят. Придумай другой.", "errors": {"login": ["занят"]}}, 400)
    cache.set(key, cache.get(key, 0) + 1, 3600)
    return _issue(request, child, created=True)


@device_required
def account(request):
    """Кабинет в приложении: GET — логин/почта/телефон; POST {action, ...} — привязать/отвязать почту и телефон,
    сменить пароль (со старым). Подтверждения кодом нет: письма и SMS сервер не отправляет."""
    from django.utils import timezone
    from apps.accounts.identity import ContactError, change_password, clear_contact, set_contact
    child = request.child
    if request.method == "GET":
        return _json({"ok": True, "child": _profile(child)})
    if request.method != "POST":
        return _json({"ok": False, "error": "метод"}, 405)
    data = _body(request)
    action = str(data.get("action") or "")
    msg = ""
    try:
        if action in ("set_email", "set_phone"):
            field = action[4:]
            val = set_contact(child, field, str(data.get("value") or "")[:300])
            msg = (f"Почта {val} привязана. Теперь можно входить по ней вместо логина." if field == "email"
                   else f"Телефон {val} привязан. Теперь можно входить по нему вместо логина.")
        elif action in ("remove_email", "remove_phone"):
            field = action[7:]
            clear_contact(child, field)
            msg = "Почта отвязана." if field == "email" else "Телефон отвязан."
        elif action == "password":
            if not _rate_ok("pwchange:" + str(child.pk), 10):
                return _json({"ok": False, "error": "слишком часто"}, 429)
            change_password(child, str(data.get("old") or "")[:128], str(data.get("new") or "")[:200],
                            None if data.get("new2") is None else str(data.get("new2"))[:200])
            child.devices.filter(revoked_at__isnull=True).exclude(pk=request.app_device.pk).update(revoked_at=timezone.now())
            msg = "Пароль изменён. На других устройствах нужно будет войти заново."
        else:
            return _json({"ok": False, "error": "Неизвестное действие."}, 400)
    except ContactError as e:
        return _json({"ok": False, "error": str(e)}, 400)
    child.refresh_from_db()
    return _json({"ok": True, "message": msg, "child": _profile(child)})


@csrf_exempt
@require_POST
def forgot(request):
    """«Забыл пароль» (D-1200): честный ответ — пока восстановление через администратора. Писем не шлём."""
    from apps.accounts.views import FORGOT_MSG
    return _json({"ok": True, "sent": False, "message": FORGOT_MSG})


# ---------- Обновление приложения по сети ----------
# Файлы публикует android/publish_apk.sh в APP_DIST_DIR (на сервере /srv/school-site/app-dist, вне кода,
# чтобы откат кода не трогал опубликованный APK); nginx отдаёт их как /app/version.json и /app/school-site.apk.

def app_dist_dir():
    from pathlib import Path
    return Path(getattr(settings, "APP_DIST_DIR", "") or (Path(settings.BASE_DIR).parent / "app-dist"))


@require_GET
def version(request):
    """Последняя опубликованная версия APK (без входа: проверка идёт ещё до выбора ребёнка)."""
    try:
        data = json.loads((app_dist_dir() / "version.json").read_text(encoding="utf-8"))
        out = {
            "version_code": int(data["version_code"]),
            "version_name": str(data.get("version_name", "")),
            "sha256": str(data["sha256"]).lower(),
            "size": int(data.get("size") or 0),
            "changelog": [str(x) for x in (data.get("changelog") or [])][:20],
            "apk_path": "/app/school-site.apk",
        }
    except (OSError, ValueError, KeyError, TypeError):
        return _json({"version_code": 0}, 200)
    resp = _json(out)
    resp["Cache-Control"] = "no-store"
    return resp
