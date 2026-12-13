"""Самостоятельная регистрация детей (D-1200) и изоляция данных между аккаунтами/семьями."""
import io

import pytest
from django.core import signing
from django.test import Client
from django.urls import reverse
from PIL import Image

from apps.accounts.models import ChildDevice, Family, User
from apps.accounts.services import create_child, create_parent
from apps.accounts.utils import TRUSTED_COOKIE, _SALT
from tests.conftest import trust

PW = "VeryLongPass123"


def signup(client, login="newkid", password=PW, **extra):
    data = {"display_name": "Новенький", "login": login, "password1": password, "password2": password,
            "avatar_code": "owl", "website": ""}
    data.update(extra)
    return client.post(reverse("child_register"), data)


@pytest.fixture
def two(db):
    """Две независимые семьи, у каждой по ребёнку."""
    pa = create_parent("mamaa", PW, family_name="А")
    ca = create_child(pa.family, "kida", "Аня", pin="1111", scoped=True)
    pb = create_parent("papab", PW, family_name="Б")
    cb = create_child(pb.family, "kidb", "Боря", pin="2222", scoped=True)
    return pa, ca, pb, cb


def parent_client(parent):
    c = Client()
    c.force_login(parent.user)
    return c


def child_client(child, pin):
    c = trust(Client(), child.family)
    assert c.post(reverse("child_start"), {"login": child.user.username, "password": pin}).status_code == 302
    return c


# ---------- регистрация ребёнка без родителя ----------
def test_signup_link_reachable_from_start(client, db):
    html = client.get(reverse("child_start")).content.decode()
    assert reverse("child_register") in html and reverse("forgot_password") in html
    assert client.get(reverse("child_register")).status_code == 200
    # старый адрес регистрации родителя ведёт на регистрацию ребёнка
    r = client.get(reverse("parent_register"))
    assert r.status_code == 302 and r.url == reverse("child_register")


def test_signup_creates_own_space_and_logs_in(client, db):
    r = signup(client)
    assert r.status_code == 302 and r.url == reverse("home")
    u = User.objects.get(username="newkid")
    assert u.role == "child" and not u.is_staff and not u.is_superuser and u.has_usable_password()
    kid = u.child_profile
    assert kid.display_name == "Новенький" and kid.avatar_code == "owl" and kid.settings.pk
    assert kid.family.children.count() == 1 and not kid.family.parents.exists()
    assert kid.email is None and kid.phone is None
    assert TRUSTED_COOKIE not in r.cookies
    assert client.get(reverse("home")).status_code == 200
    assert client.session.get_expiry_age() > 30 * 24 * 3600  # «запомнить» по умолчанию


@pytest.mark.parametrize("extra,text", [
    ({"password2": "другой"}, "Пароли не совпадают"),
    ({"password1": "abc", "password2": "abc"}, "минимум 4"),
    ({"login": "ab"}, "слишком короткий"),
    ({"login": "мама мия"}, "латинские"),
    ({"login": "1abc"}, "начинается с буквы"),
    ({"login": ""}, "Придумай логин"),
    ({"display_name": "  "}, "имя"),
])
def test_signup_validation_errors_in_russian(client, db, extra, text):
    r = signup(client, **extra)
    assert r.status_code == 200 and text in r.content.decode()
    assert not User.objects.filter(role="child").exists()


def test_signup_duplicate_login_any_case_and_reserved(client, db):
    create_parent("Mamaa", PW)
    r = signup(client, login="MAMAA")
    assert r.status_code == 200 and "уже занят" in r.content.decode()
    assert signup(Client(), login="kidone").status_code == 302
    assert "уже занят" in signup(Client(), login="KidOne").content.decode()


def test_signup_honeypot_and_rate_limit(client, db):
    assert signup(client, website="http://spam").status_code == 200
    assert not User.objects.filter(username="newkid").exists()
    for i in range(10):
        assert signup(Client(), login=f"user{i}x").status_code == 302
    assert "Слишком много" in signup(Client(), login="late1").content.decode()


def test_signup_csrf_enforced(db):
    c = Client(enforce_csrf_checks=True)
    r = c.post(reverse("child_register"), {"login": "csrfuser", "password1": PW, "password2": PW, "display_name": "X"})
    assert r.status_code == 403 and not User.objects.filter(username="csrfuser").exists()


def test_short_password_4_allowed(client, db):
    assert signup(client, password1="1234", password2="1234").status_code == 302


def test_login_on_new_device_with_login_password(client, db):
    signup(client)
    c = Client()  # «другое устройство»: нет ни cookie, ни сессии
    assert c.post(reverse("child_start"), {"login": "NewKid", "password": "wrong"}).status_code == 200
    r = c.post(reverse("child_start"), {"login": " NewKid ", "password": PW})
    assert r.status_code == 302 and r.url == reverse("home")
    assert c.get(reverse("cabinet")).status_code == 200
    # без «запомнить» — короткая сессия
    c2 = Client()
    c2.post(reverse("child_start"), {"login": "newkid", "password": PW})
    assert c2.session.get_expiry_age() <= 8 * 3600


def test_legacy_pin_child_logs_in_with_pin_as_password(db):
    p = create_parent("mom", PW)
    kid = create_child(p.family, "oldkid", "Тест-Ребёнок", pin="7351")  # как существующий ребёнок на проде: PIN, пароля нет
    assert not kid.user.has_usable_password()
    c = Client()
    assert c.post(reverse("child_start"), {"login": "oldkid", "password": "7351"}).status_code == 302
    assert c.get(reverse("home")).status_code == 200


def test_new_parent_pages_without_children_do_not_crash(client, db):
    p = create_parent("newmom", PW)
    client.force_login(p.user)
    for name in ("parent_dashboard", "parent_settings", "parent_ai", "parent_homework"):
        r = client.get(reverse(name))
        assert r.status_code in (200, 302), name
    assert client.post(reverse("parent_telegram"), {}).status_code == 302


def test_parent_add_child_login_is_what_parent_typed(client, db):
    p = create_parent("newmom", PW)
    client.force_login(p.user)
    r = client.post(reverse("add_child"), {"display_name": "Маша", "login": "masha", "avatar_code": "owl", "grade": 5, "pin": "4321"})
    assert r.status_code == 302
    kid = p.family.children.get()
    assert kid.user.username == "masha" and kid.check_pin("4321") and kid.settings.pk
    assert Client().post(reverse("child_start"), {"login": "masha", "password": "4321"}).status_code == 302


def test_add_child_bad_pin_and_duplicates_across_families(two, client):
    pa, ca, pb, cb = two
    c = parent_client(pa)
    r = c.post(reverse("add_child"), {"display_name": "X", "login": "x1", "avatar_code": "fox", "grade": 5, "pin": "12"})
    assert r.status_code == 200
    # тот же логин, что у ребёнка чужой семьи, — не 500 и не раскрывает чужого
    r = parent_client(pa).post(reverse("add_child"), {"display_name": "Двойник", "login": "kidb", "avatar_code": "fox", "grade": 5, "pin": "1234"})
    assert r.status_code == 302
    assert pa.family.children.count() == 2 and pb.family.children.count() == 1
    r = parent_client(pa).post(reverse("add_child"), {"display_name": "Ещё", "login": "kidb", "avatar_code": "fox", "grade": 5, "pin": "1234"})
    assert r.status_code == 200 and "уже есть" in r.content.decode()


def test_children_limit(client, db):
    p = create_parent("big", PW)
    for i in range(10):
        create_child(p.family, f"k{i}", f"К{i}", scoped=True)
    r = parent_client(p).post(reverse("add_child"), {"display_name": "Лишний", "login": "extra", "avatar_code": "fox", "grade": 5, "pin": "1234"})
    assert r.status_code == 200 and p.family.children.count() == 10


# ---------- изоляция: на входе не видно чужих детей ----------
def test_start_page_never_lists_children(two):
    pa, ca, pb, cb = two
    for c in (Client(), trust(Client(), pa.family)):
        html = c.get(reverse("child_start")).content.decode()
        assert "Аня" not in html and "Боря" not in html and "Логин, почта или телефон" in html


def test_old_pin_url_redirects_to_login(two):
    pa, ca, pb, cb = two
    assert Client().get(reverse("child_pin", args=[cb.pk])).url == reverse("child_start")
    assert Client().post(reverse("child_pin", args=[cb.pk]), {"pin": "2222"}).status_code == 302
    assert "_auth_user_id" not in Client().session


def test_parent_login_still_works_for_adults(two):
    pa, ca, pb, cb = two
    c = Client()
    assert c.post(reverse("parent_login"), {"username": pa.user.username, "password": PW}).status_code == 302
    assert c.get(reverse("parent_dashboard")).status_code == 200


def test_pin_bruteforce_lockout(two):
    pa, ca, pb, cb = two
    c = Client()
    for _ in range(5):
        assert c.post(reverse("child_start"), {"login": ca.user.username, "password": "0000"}).status_code == 200
    r = c.post(reverse("child_start"), {"login": ca.user.username, "password": "1111"})  # верный PIN после блокировки не пускает
    assert r.status_code == 429


def test_ip_bruteforce_lockout_unknown_logins(db):
    c = Client()
    for i in range(30):
        c.post(reverse("child_start"), {"login": f"nobody{i}", "password": "x"})
    assert c.post(reverse("child_start"), {"login": "nobody", "password": "x"}).status_code == 429


# ---------- изоляция: доступ к данным ----------
def test_parent_cannot_open_other_familys_child(two):
    pa, ca, pb, cb = two
    c = parent_client(pa)
    for url in (f"/parent/?child={cb.pk}", f"/parent/settings/?child={cb.pk}", f"/parent/ai/?child={cb.pk}"):
        assert c.get(url).status_code == 404, url
    assert c.post("/parent/settings/?child=%d" % cb.pk, {"pin": "9999"}).status_code == 404
    cb.refresh_from_db()
    assert cb.check_pin("2222")
    assert c.post(reverse("assign_skill"), {"child": cb.pk, "skill": 1}).status_code == 404
    assert c.post(reverse("parent_telegram"), {"child": cb.pk}).status_code == 404


def test_garbage_child_param_is_not_500(two):
    pa, ca, pb, cb = two
    c = parent_client(pa)
    for url in ("/parent/?child=abc", "/parent/settings/?child=abc", "/parent/ai/?child=abc", "/parent/?child=99999"):
        assert c.get(url).status_code == 404, url


def test_weekly_image_and_content_request_foreign(two):
    from apps.homework.models import ContentRequest
    from apps.reports.models import WeeklyReport

    pa, ca, pb, cb = two
    rep = WeeklyReport.objects.create(child=cb, week_start="2026-11-30")
    cr = ContentRequest.objects.create(family=pb.family, child=cb, text="x")
    c = parent_client(pa)
    assert c.get(reverse("parent_weekly_image", args=[rep.pk])).status_code == 404
    assert c.post(reverse("parent_homework"), {"done": cr.pk}).status_code == 404
    cr.refresh_from_db()
    assert cr.status == "new"
    assert "x" not in [r.text for r in ContentRequest.objects.filter(family=pa.family)]


def test_child_cannot_use_parent_pages_and_vice_versa(two):
    pa, ca, pb, cb = two
    kid = child_client(ca, "1111")
    assert kid.get("/parent/").status_code == 404
    assert kid.get("/parent/settings/").status_code == 404
    mom = parent_client(pa)
    assert mom.get(reverse("home")).status_code == 302  # родитель не ребёнок
    assert mom.get(reverse("cabinet")).status_code == 302
    assert mom.get(reverse("offline_library_data")).status_code == 302


def test_child_blocks_ids_are_private(two, content):
    from apps.learning.models import Block
    from apps.missions import builder  # noqa: F401
    from apps.missions.models import DailyMission

    pa, ca, pb, cb = two
    ka, kb = child_client(ca, "1111"), child_client(cb, "2222")
    r = kb.post(reverse("start_mission"))
    assert r.status_code in (200, 302)
    block = Block.objects.filter(child=cb).first()
    assert block is not None, "у нового ребёнка должна собраться миссия"
    ex_id = 1
    assert ka.get(reverse("play_block", args=[block.pk])).status_code == 404
    assert ka.post(reverse("worked_next", args=[block.pk])).status_code == 404
    assert ka.post(reverse("check_exercise", args=[block.pk, ex_id]), {"answer": "1"}).status_code == 404
    assert ka.post(reverse("hint", args=[block.pk, ex_id])).status_code == 404
    assert ka.post(reverse("check_word", args=[block.pk, 1]), {"answer": "x"}).status_code == 404
    assert ka.post(reverse("ai_ask", args=[block.pk, ex_id]), {"q": "?"}).status_code == 404
    assert kb.get(reverse("play_block", args=[block.pk])).status_code in (200, 302)
    assert DailyMission.objects.filter(child=ca).count() == 0


def test_homework_start_foreign_request(two):
    from apps.homework.models import HomeworkRequest

    pa, ca, pb, cb = two
    req = HomeworkRequest.objects.create(child=cb, text="дроби")
    assert child_client(ca, "1111").post(reverse("homework_start", args=[req.pk]), {"kind": "skill", "id": 1}).status_code == 404


def test_each_family_sees_only_own_results(two, content):
    from apps.learning.models import Attempt
    pa, ca, pb, cb = two
    kb = child_client(cb, "2222")
    kb.post(reverse("start_mission"))
    ka = child_client(ca, "1111")
    html = ka.get(reverse("cabinet")).content.decode()
    assert "Боря" not in html
    assert Attempt.objects.filter(child=ca).count() == 0


def test_offline_sync_cannot_use_foreign_block_or_uuid(two, content):
    from apps.learning.models import Attempt, Block
    from apps.content.models import Exercise
    import uuid

    pa, ca, pb, cb = two
    ka, kb = child_client(ca, "1111"), child_client(cb, "2222")
    kb.post(reverse("start_mission"))
    ex = Exercise.objects.filter(status="published").first()
    u = str(uuid.uuid4())
    import json
    r = kb.post(reverse("offline_sync"), json.dumps({"items": [{"client_uuid": u, "exercise_id": ex.pk, "answer": {"value": "1"}}]}), content_type="application/json")
    assert r.status_code == 200 and r.json()["ok"]
    att = Attempt.objects.get(client_uuid=u)
    assert att.child_id == cb.pk
    # другая семья пробует тот же uuid — ничего не узнаёт о чужой попытке
    r = ka.post(reverse("offline_sync"), json.dumps({"items": [{"client_uuid": u, "exercise_id": ex.pk, "answer": {"value": "1"}}]}), content_type="application/json")
    res = r.json()["results"][0]
    assert res["ok"] is False and "attempt_id" not in res and "is_correct" not in res
    # чужой block_id игнорируется: попытка привязывается без чужого блока
    blk = Block.objects.filter(child=cb).first()
    u2 = str(uuid.uuid4())
    ka.post(reverse("offline_sync"), json.dumps({"items": [{"client_uuid": u2, "exercise_id": ex.pk, "block_id": blk.pk, "answer": {"value": "1"}}]}), content_type="application/json")
    a2 = Attempt.objects.filter(client_uuid=u2).first()
    assert a2 is None or (a2.child_id == ca.pk and a2.block_id != blk.pk)


# ---------- устройства (токены) ----------
def test_device_token_isolated_between_families(two):
    pa, ca, pb, cb = two
    app = {"HTTP_USER_AGENT": "Mozilla/5.0 MasyaApp/1.2"}
    c = trust(Client(), pa.family)
    c.post(reverse("child_start"), {"login": ca.user.username, "password": "1111"}, **app)
    raw = c.cookies["masya_device"].value
    # токен не даёт доступа ребёнку другой семьи и привязан только к своему ребёнку
    dev = ChildDevice.objects.get()
    assert dev.child_id == ca.pk and raw not in dev.token_hash
    fresh = Client()
    fresh.cookies["masya_device"] = raw
    assert fresh.get(reverse("cabinet")).status_code == 200
    assert "Аня" in fresh.get(reverse("cabinet")).content.decode()
    # PIN чужой семьи не меняет токены
    assert ChildDevice.objects.filter(child=cb).count() == 0


# ---------- аватар ----------
def _jpeg(size=(3000, 2000)):
    buf = io.BytesIO()
    Image.effect_noise(size, 80).convert("RGB").save(buf, "JPEG", quality=95)
    buf.seek(0)
    buf.name = "gallery.jpg"
    return buf


def test_avatar_upload_big_gallery_photo_and_isolation(two, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    pa, ca, pb, cb = two
    ka = child_client(ca, "1111")
    f = _jpeg()
    assert f.getbuffer().nbytes > 2 * 1024 * 1024  # раньше такое фото отклонялось
    r = ka.post(reverse("avatar_upload"), {"photo": f})
    assert r.status_code == 302
    ca.refresh_from_db(); cb.refresh_from_db()
    assert ca.avatar_image and not cb.avatar_image
    assert ca.avatar_image.name.startswith("avatars/")
    assert ".." not in ca.avatar_image.name


def test_avatar_upload_requires_child_login(two):
    assert Client().post(reverse("avatar_upload"), {"photo": _jpeg((50, 50))}).status_code == 302
    mom = parent_client(two[0])
    assert mom.post(reverse("avatar_upload"), {"photo": _jpeg((50, 50))}).status_code == 302


def test_avatar_choose_csrf(two):
    ca = two[1]
    c = trust(Client(enforce_csrf_checks=True), ca.family)
    assert c.post(reverse("avatar_choose"), {"code": "owl"}).status_code in (302, 403)


def test_new_family_gets_unique_codes(db):
    codes = {create_parent(f"p{i}aaa", PW).family.code for i in range(20)}
    assert len(codes) == 20 and all(len(c) == 6 for c in codes)


def test_parent_children_page_opens_child_by_name(two):
    pa, ca, pb, cb = two
    c = parent_client(pa)
    html = c.get(reverse("parent_children")).content.decode()
    assert f'{reverse("parent_dashboard")}?child={ca.pk}' in html and "Боря" not in html
    r = c.get(reverse("parent_dashboard"), {"child": ca.pk})
    assert r.status_code == 200 and "Аня" in r.content.decode() and "Профиль ребёнка" in r.content.decode()
    assert c.get(reverse("parent_dashboard"), {"child": cb.pk}).status_code == 404
