"""API автономного приложения (D-720): вход по PIN → токен, синхронизация без дублей, CSRF не нужен."""
import json
import uuid

import pytest
from django.test import Client
from django.urls import reverse

from apps.content.models import Exercise
from apps.learning.models import Attempt
from apps.rewards.stars import balance


def post(client, name, data, token=None):
    kw = {"content_type": "application/json"}
    if token:
        kw["HTTP_AUTHORIZATION"] = f"Device {token}"
    return client.post(reverse(name), json.dumps(data), **kw)


def get(client, name, token=None, **params):
    kw = {"HTTP_AUTHORIZATION": f"Device {token}"} if token else {}
    return client.get(reverse(name), params, **kw)


def ftok(child):
    from apps.learning.app_api import _family_token
    return _family_token(child.family.parents.first().user)


@pytest.fixture
def api():
    return Client(enforce_csrf_checks=True)  # как настоящий телефон: без CSRF-токена


@pytest.fixture
def token(api, family):
    _, child = family
    r = post(api, "app_login", {"login": child.user.username, "password": "1234"})  # D-1200: логин + пароль (PIN)
    assert r.status_code == 200, r.content
    return r.json()["token"]


def test_parent_login_gives_family_token_and_only_own_children(api, family):
    from apps.accounts.services import create_child, create_parent
    parent, child = family
    stranger = create_parent("othermom", "pass", "", "Чужие")
    alien = create_child(stranger.family, "alien1", "Чужак", pin="5555")
    # без входа родителя детей не показываем никому
    assert post(api, "app_children", {}).status_code == 401
    assert post(api, "app_children", {"family_token": "garbage"}).status_code == 401
    assert post(api, "app_parent_login", {"username": "parent1", "password": "wrong"}).status_code == 403
    r = post(api, "app_parent_login", {"username": "Parent1", "password": "VeryLongPass123"})
    assert r.status_code == 200 and "sessionid" not in r.cookies
    body = r.json()
    assert [k["id"] for k in body["children"]] == [child.pk] and set(body["children"][0]) == {"id", "name", "avatar_code"}
    ft = body["family_token"]
    assert [k["id"] for k in post(api, "app_children", {"family_token": ft}).json()["children"]] == [child.pk]
    # чужого ребёнка своим «семейным» токеном не открыть
    assert post(api, "app_login", {"family_token": ft, "child_id": alien.pk, "pin": "5555"}).status_code == 404
    # ребёнок не может войти как родитель
    assert post(api, "app_parent_login", {"username": "kid1", "password": "1234"}).status_code == 403
    # смена пароля родителя отзывает токен
    parent.user.set_password("newpw"); parent.user.save()
    assert post(api, "app_children", {"family_token": ft}).status_code == 401


def test_parent_login_bruteforce_locked(api, family):
    for _ in range(10):
        post(api, "app_parent_login", {"username": "parent1", "password": "nope"})
    assert post(api, "app_parent_login", {"username": "parent1", "password": "VeryLongPass123"}).status_code == 429


def test_login_wrong_pin_and_lock(api, family):
    _, child = family
    for _ in range(5):
        assert post(api, "app_login", {"family_token": ftok(child), "child_id": child.pk, "pin": "0000"}).status_code == 403
    r = post(api, "app_login", {"family_token": ftok(child), "child_id": child.pk, "pin": "1234"})
    assert r.status_code == 429 and r.json()["locked"]


def test_login_returns_token_without_cookie(api, family):
    _, child = family
    r = post(api, "app_login", {"family_token": ftok(child), "child_id": child.pk, "pin": "1234"})
    body = r.json()
    assert body["ok"] and len(body["token"]) > 20 and body["child"]["name"] == child.display_name
    assert "masya_device" not in r.cookies and "sessionid" not in r.cookies


def test_me_requires_token(api, token):
    assert get(api, "app_me").status_code == 401
    assert get(api, "app_me", token="nope").status_code == 401
    r = get(api, "app_me", token=token)
    assert r.status_code == 200 and r.json()["child"]["stars"] == 0


def test_sync_idempotent_no_duplicate_stars(api, token, family, content):
    _, child = family
    ex = Exercise.objects.filter(type="number_input", status="published").first()
    item = {"client_uuid": str(uuid.uuid4()), "exercise_id": ex.id, "answer": {"value": ex.answer["value"]},
            "attempt_no": 1, "client_correct": True, "client_final": True, "context": "free",
            "client_created_at": "2026-12-03T10:00:00+03:00"}
    r1 = post(api, "app_sync", {"items": [item]}, token)
    assert r1.status_code == 200, r1.content
    res = r1.json()["results"][0]
    assert res["ok"] and not res["duplicate"] and res["is_correct"] and res["client_uuid"] == item["client_uuid"]
    stars_after_first = balance(child)
    r2 = post(api, "app_sync", {"items": [item, item]}, token)
    assert all(x["duplicate"] for x in r2.json()["results"])
    assert Attempt.objects.filter(client_uuid=item["client_uuid"]).count() == 1
    assert balance(child) == stars_after_first


def test_sync_wrong_answer_is_final(api, token, content):
    ex = Exercise.objects.filter(type="number_input", status="published").first()
    item = {"client_uuid": str(uuid.uuid4()), "exercise_id": ex.id, "answer": {"value": "-999999"}, "attempt_no": 1}
    res = post(api, "app_sync", {"items": [item]}, token).json()["results"][0]
    assert res["ok"] and res["is_correct"] is False and res["is_final"] is True


def test_sync_validates(api, token, content):
    bad = [{"client_uuid": "x", "exercise_id": 1}, {"client_uuid": str(uuid.uuid4()), "exercise_id": "abc"},
           {"client_uuid": str(uuid.uuid4()), "exercise_id": 99999999}, "str"]
    r = post(api, "app_sync", {"items": bad}, token)
    assert r.status_code == 200
    assert [x["ok"] for x in r.json()["results"]] == [False, False, False, False]
    assert post(api, "app_sync", {"items": "nope"}, token).status_code == 400
    assert post(api, "app_sync", {"items": [{}] * 301}, token).status_code == 400


def test_sync_foreign_uuid_rejected(api, token, family, content):
    from apps.accounts.services import create_child
    parent, child = family
    other = create_child(parent.family, "kid2", "Боря", pin="4321")
    ex = Exercise.objects.filter(type="number_input", status="published").first()
    u = str(uuid.uuid4())
    tok2 = post(api, "app_login", {"family_token": ftok(other), "child_id": other.pk, "pin": "4321"}).json()["token"]
    post(api, "app_sync", {"items": [{"client_uuid": u, "exercise_id": ex.id, "answer": {"value": "1"}}]}, tok2)
    res = post(api, "app_sync", {"items": [{"client_uuid": u, "exercise_id": ex.id, "answer": {"value": "1"}}]}, token).json()
    assert res["results"][0]["ok"] is False
    assert Attempt.objects.filter(child=child).count() == 0


def test_library_same_version(api, token, content):
    r = get(api, "app_library", token=token)
    lib = r.json()
    assert lib["ok"] and lib["counts"]["exercises"] > 0 and "assets" not in lib
    r2 = get(api, "app_library", token=token, have=lib["version"])
    assert r2.json() == {"ok": True, "same": True, "version": lib["version"]}


def test_logout_revokes(api, token):
    assert post(api, "app_logout", {}, token).status_code == 200
    assert get(api, "app_me", token=token).status_code == 401


def test_cookie_session_not_used_for_api(client, family, token):
    """Вход ребёнка на сайте (cookie) не даёт доступа к API без токена."""
    _, child = family
    client.post(reverse("child_start"), {"login": child.user.username, "password": "1234"})
    assert client.get(reverse("app_me")).status_code == 401


def test_export_app_library(tmp_path, content):
    from django.core.management import call_command
    call_command("export_app_library", str(tmp_path))
    idx = json.loads((tmp_path / "index.json").read_text())
    assert idx["grades"] and (tmp_path / f"library-{idx['grades'][0]}.json").exists()


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


def _jpeg_b64(size=(3000, 2000), orientation=None):
    import base64
    import io

    from PIL import Image
    img = Image.new("RGB", size, (10, 120, 200))
    b = io.BytesIO()
    if orientation:
        exif = Image.Exif()
        exif[0x0112] = orientation
        img.save(b, "JPEG", exif=exif.tobytes())
    else:
        img.save(b, "JPEG")
    return base64.b64encode(b.getvalue()).decode()


def test_app_avatar_photo_and_code(api, token, family, media):
    _, child = family
    r = post(api, "app_avatar", {"image_base64": "data:image/jpeg;base64," + _jpeg_b64(orientation=6)}, token)
    assert r.status_code == 200, r.content
    child.refresh_from_db()
    assert child.avatar_image and r.json()["child"]["photo_url"].startswith("/media/avatars/")
    from PIL import Image
    with Image.open(child.avatar_image.path) as im:
        assert im.size == (256, 256)
    r = post(api, "app_avatar", {"avatar_code": "panda"}, token)
    child.refresh_from_db()
    assert r.json()["ok"] and not child.avatar_image and child.avatar_code == "panda"


def test_app_avatar_rejects_garbage(api, token, media):
    assert post(api, "app_avatar", {"image_base64": "bm90IGFuIGltYWdl"}, token).status_code == 400
    assert post(api, "app_avatar", {"image_base64": "%%%"}, token).status_code == 400
    assert post(api, "app_avatar", {"avatar_code": "../../x"}, token).status_code == 400
    assert post(api, "app_avatar", {"avatar_code": "fox"}).status_code == 401


def test_site_upload_big_phone_photo(client, family, media):
    """Фото 8 МБ с телефона (раньше лимит был 2 МБ) принимается и ужимается до 256×256."""
    import io

    from PIL import Image
    _, kid = family
    client.post(reverse("child_start"), {"login": kid.user.username, "password": "1234"})
    import os
    b = io.BytesIO()
    Image.frombytes("RGB", (2400, 1800), os.urandom(2400 * 1800 * 3)).save(b, "JPEG", quality=100)
    assert b.tell() > 2 * 1024 * 1024
    b.seek(0)
    b.name = "IMG_0001.jpg"
    r = client.post(reverse("avatar_upload"), {"photo": b})
    assert r.status_code == 302
    kid.refresh_from_db()
    assert kid.avatar_image


def test_app_photo_roundtrip(api, token, media):
    assert get(api, "app_photo", token=token).json()["data_url"] == ""
    post(api, "app_avatar", {"image_base64": _jpeg_b64((800, 600))}, token)
    d = get(api, "app_photo", token=token).json()["data_url"]
    assert d.startswith("data:image/jpeg;base64,") and len(d) > 500


def test_sync_known_topics_items(api, token, family, content):
    """«Знаю, пропустить» из приложения: элемент known_topic в sync, без звёзд, снимается known:false."""
    from apps.content.models import Skill
    _, child = family
    sk = Skill.objects.filter(status="published").first() if hasattr(Skill, "status") else Skill.objects.first()
    stars0 = balance(child)
    r = post(api, "app_sync", {"items": [{"client_uuid": f"known-{sk.id}", "type": "known_topic", "skill_id": sk.id, "known": True}]}, token)
    body = r.json()
    assert r.status_code == 200 and body["results"][0]["ok"] and body["results"][0]["client_uuid"] == f"known-{sk.id}"
    assert sk.id in body["known_topics"]["skill_ids"] and sk.id in body["child"]["known_topics"]["skill_ids"]
    assert balance(child) == stars0
    assert sk.id in get(api, "app_me", token=token).json()["child"]["known_topics"]["skill_ids"]
    r = post(api, "app_sync", {"items": [{"client_uuid": f"known-{sk.id}", "type": "known_topic", "skill_id": sk.id, "known": False}]}, token)
    assert sk.id not in r.json()["known_topics"]["skill_ids"]
    r = post(api, "app_sync", {"items": [], "known_topics": {"skill_ids": [sk.id], "action": "add"}}, token)
    assert r.json()["known_topics_sync"]["ok"] and sk.id in r.json()["known_topics"]["skill_ids"]


def test_app_old_parent_register_and_add_child_disabled(api, db):
    from apps.accounts.models import User
    r = post(api, "app_register", {"username": "NewMama", "password": "1234"})
    assert r.status_code == 400 and r.json()["need_update"] and "Обнови" in r.json()["error"]
    assert post(api, "app_add_child", {"family_token": "x", "name": "Петя", "pin": "4321"}).status_code == 400
    assert not User.objects.exists()


def test_app_signup_without_email_then_login_on_other_phone(api, db):
    """Регистрация в приложении без почты → токен; вход тем же логином на «другом телефоне» (чистое хранилище)."""
    from apps.accounts.models import ChildDevice, User
    r = post(api, "app_signup", {"name": "Петя", "login": "Petya2014", "password": "12345", "avatar_code": "owl"})
    assert r.status_code == 200, r.content
    d = r.json()
    assert d["token"] and d["created"] and d["child"]["name"] == "Петя" and d["child"]["login"] == "petya2014"
    assert d["child"]["avatar_code"] == "owl" and d["child"]["email"] == "" and d["child"]["phone"] == ""
    u = User.objects.get(username="petya2014")
    assert u.role == "child" and not u.child_profile.family.parents.exists()
    assert get(api, "app_me", token=d["token"]).json()["child"]["id"] == u.child_profile.pk
    # ошибки
    assert post(api, "app_signup", {"name": "X", "login": "petya2014", "password": "12345"}).json()["error"].startswith("Такой логин")
    assert "минимум 4" in post(api, "app_signup", {"name": "X", "login": "abcd", "password": "123"}).json()["error"]
    assert post(api, "app_signup", {"name": "", "login": "abcd", "password": "1234"}).status_code == 400
    # другой телефон
    phone2 = Client(enforce_csrf_checks=True)
    assert post(phone2, "app_login", {"login": "petya2014", "password": "nope"}).status_code == 403
    r2 = post(phone2, "app_login", {"login": "PETYA2014", "password": "12345"})
    assert r2.status_code == 200 and r2.json()["token"] != d["token"] and r2.json()["child"]["login"] == "petya2014"
    assert ChildDevice.objects.filter(child=u.child_profile, revoked_at__isnull=True).count() == 2


def test_app_account_bind_email_phone_and_login_by_them(api, family, token):
    _, child = family
    r = post(api, "app_account", {"action": "set_email", "value": " Anya@Example.ORG "}, token=token)
    assert r.status_code == 200 and r.json()["child"]["email"] == "anya@example.org"
    r = post(api, "app_account", {"action": "set_phone", "value": "8 (029) 123-45-67"}, token=token)
    assert r.status_code == 200 and r.json()["child"]["phone"] == "+375291234567"
    assert get(api, "app_account", token=token).json()["child"]["phone"] == "+375291234567"
    assert post(api, "app_account", {"action": "set_email", "value": "не почта"}, token=token).status_code == 400
    assert post(api, "app_account", {"action": "set_phone", "value": "12"}, token=token).status_code == 400
    assert post(api, "app_account", {"action": "set_email", "value": "x@y.z"}).status_code == 401
    for ident in ("anya@example.org", "+375 29 123 45 67", "80291234567"):
        assert post(Client(), "app_login", {"login": ident, "password": "1234"}).status_code == 200, ident
    assert post(api, "app_account", {"action": "remove_phone"}, token=token).json()["child"]["phone"] == ""
    assert post(Client(), "app_login", {"login": "+375291234567", "password": "1234"}).status_code == 403


def test_app_change_password_revokes_other_phones(api, family, token):
    from apps.accounts.models import ChildDevice
    _, child = family
    other = post(Client(), "app_login", {"login": child.user.username, "password": "1234"}).json()["token"]
    assert post(api, "app_account", {"action": "password", "old": "0000", "new": "abcd"}, token=token).status_code == 400
    assert post(api, "app_account", {"action": "password", "old": "1234", "new": "abc"}, token=token).status_code == 400
    r = post(api, "app_account", {"action": "password", "old": "1234", "new": "abcd", "new2": "abcd"}, token=token)
    assert r.status_code == 200
    assert get(api, "app_me", token=token).status_code == 200      # этот телефон остаётся
    assert get(api, "app_me", token=other).status_code == 401      # другой выходит
    assert post(Client(), "app_login", {"login": child.user.username, "password": "1234"}).status_code == 403  # старый PIN больше не подходит
    assert post(Client(), "app_login", {"login": child.user.username, "password": "abcd"}).status_code == 200
    assert ChildDevice.objects.filter(child=child).count() >= 3


def test_app_forgot_is_honest(api, family, mailoutbox):
    r = post(api, "app_forgot", {"email": "p1@example.org"})
    assert r.status_code == 200 and r.json()["sent"] is False and "администратор" in r.json()["message"]
    assert len(mailoutbox) == 0


def test_app_version_endpoint(client, settings, tmp_path):
    settings.APP_DIST_DIR = str(tmp_path)
    r = client.get("/api/app/version/")
    assert r.status_code == 200 and r.json()["version_code"] == 0
    (tmp_path / "version.json").write_text(json.dumps({
        "version_code": 5, "version_name": "1.4", "sha256": "AB" * 32, "size": 10,
        "changelog": ["Регистрация в приложении"]}), encoding="utf-8")
    d = client.get("/api/app/version/").json()
    assert d["version_code"] == 5 and d["version_name"] == "1.4" and d["sha256"] == "ab" * 32
    assert d["apk_path"] == "/app/school-site.apk" and d["changelog"] == ["Регистрация в приложении"]
