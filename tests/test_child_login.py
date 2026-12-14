"""D-1200: вход ребёнка без родителя, привязка почты/телефона в кабинете, смена пароля, изоляция."""
import pytest
from django.test import Client
from django.urls import reverse

from apps.accounts.identity import ContactError, normalize_email, normalize_phone
from apps.accounts.models import ChildDevice
from apps.accounts.services import create_child, create_parent, register_child


@pytest.mark.parametrize("raw,out", [
    ("+375 (29) 123-45-67", "+375291234567"),
    ("80291234567", "+375291234567"),
    ("8 029 123 45 67", "+375291234567"),
    ("375291234567", "+375291234567"),
    ("29 123-45-67", "+375291234567"),
    ("8 912 345-67-89", "+79123456789"),
    ("+7 912 345 67 89", "+79123456789"),
    ("+44 20 7946 0958", "+442079460958"),
])
def test_normalize_phone(raw, out):
    assert normalize_phone(raw) == out


@pytest.mark.parametrize("raw", ["", "12", "abc", "+375+29", "29-12a", "0123456789", "1" * 16, "12+34567"])
def test_normalize_phone_rejects(raw):
    with pytest.raises(ContactError):
        normalize_phone(raw)


def test_normalize_email():
    assert normalize_email(" Kid@Mail.RU ") == "kid@mail.ru"
    for bad in ("", "kid", "kid@", "@mail.ru", "a b@c.d"):
        with pytest.raises(ContactError):
            normalize_email(bad)


@pytest.fixture
def kids(db):
    a = register_child("anya", "pass1", "Аня", "fox")
    b = register_child("borya", "pass2", "Боря", "owl")
    return a, b


def login(c, ident, pw):
    return c.post(reverse("child_start"), {"login": ident, "password": pw, "remember": "1"})


def test_bind_email_phone_in_cabinet_and_login_by_them_on_site(kids):
    a, b = kids
    c = Client()
    assert login(c, "anya", "pass1").status_code == 302
    page = c.get(reverse("cabinet")).content.decode()
    assert "Имя, логин, почта, пароль" in page and "anya" in page
    acc = c.get(reverse("cabinet_account")).content.decode()
    assert "Привязать" in acc and "подтвер" not in acc.lower()   # не обещаем подтверждение кодом
    r = c.post(reverse("cabinet_account"), {"action": "set_email", "email": "Anya@Mail.ru"})
    assert r.status_code == 200 and "anya@mail.ru" in r.content.decode()
    r = c.post(reverse("cabinet_account"), {"action": "set_phone", "phone": "+375 29 111-22-33"})
    assert r.status_code == 200 and "+375291112233" in r.content.decode()
    a.refresh_from_db()
    assert a.email == "anya@mail.ru" and a.phone == "+375291112233"
    for ident in ("anya@mail.ru", "ANYA@MAIL.RU", "+375291112233", "8 029 111 22 33"):
        c2 = Client()
        r = login(c2, ident, "pass1")
        assert r.status_code == 302, ident
        assert c2.get(reverse("cabinet")).context["current_child"].pk == a.pk
    # изменить почту
    c.post(reverse("cabinet_account"), {"action": "set_email", "email": "new@mail.ru"})
    assert login(Client(), "anya@mail.ru", "pass1").status_code == 200
    assert login(Client(), "new@mail.ru", "pass1").status_code == 302
    # отвязать
    c.post(reverse("cabinet_account"), {"action": "remove_email"})
    c.post(reverse("cabinet_account"), {"action": "remove_phone"})
    a.refresh_from_db()
    assert a.email is None and a.phone is None
    assert login(Client(), "new@mail.ru", "pass1").status_code == 200


def test_contacts_unique_and_validated(kids):
    a, b = kids
    ca, cb = Client(), Client()
    login(ca, "anya", "pass1")
    login(cb, "borya", "pass2")
    assert ca.post(reverse("cabinet_account"), {"action": "set_email", "email": "x@mail.ru"}).status_code == 200
    r = cb.post(reverse("cabinet_account"), {"action": "set_email", "email": "X@MAIL.RU"})
    assert r.status_code == 400 and "уже привязана" in r.content.decode()
    ca.post(reverse("cabinet_account"), {"action": "set_phone", "phone": "80291234567"})
    r = cb.post(reverse("cabinet_account"), {"action": "set_phone", "phone": "+375 29 123 45 67"})
    assert r.status_code == 400 and "уже привязан" in r.content.decode()
    r = cb.post(reverse("cabinet_account"), {"action": "set_email", "email": "не почта"})
    assert r.status_code == 400 and "ошибка" in r.content.decode()
    r = cb.post(reverse("cabinet_account"), {"action": "set_phone", "phone": "12"})
    assert r.status_code == 400 and "Проверь номер" in r.content.decode()
    b.refresh_from_db()
    assert b.email is None and b.phone is None


def test_change_password_needs_old_and_logs_out_other_devices(kids):
    a, b = kids
    c = Client()
    login(c, "anya", "pass1")
    ChildDevice.objects.create(child=a, token_hash="f" * 64)
    r = c.post(reverse("cabinet_account"), {"action": "password", "old": "wrong", "new1": "abcd", "new2": "abcd"})
    assert r.status_code == 400 and "Старый пароль не подходит" in r.content.decode()
    r = c.post(reverse("cabinet_account"), {"action": "password", "old": "pass1", "new1": "abcd", "new2": "abce"})
    assert r.status_code == 400 and "не совпадают" in r.content.decode()
    r = c.post(reverse("cabinet_account"), {"action": "password", "old": "pass1", "new1": "abc", "new2": "abc"})
    assert r.status_code == 400 and "минимум 4" in r.content.decode()
    r = c.post(reverse("cabinet_account"), {"action": "password", "old": "pass1", "new1": "abcd", "new2": "abcd"})
    assert r.status_code == 200 and "Пароль изменён" in r.content.decode()
    assert c.get(reverse("cabinet")).status_code == 200          # текущая сессия жива
    assert not ChildDevice.objects.filter(child=a, revoked_at__isnull=True).exists()
    assert login(Client(), "anya", "pass1").status_code == 200
    assert login(Client(), "anya", "abcd").status_code == 302


def test_legacy_pin_child_changes_pin_to_password(db):
    p = create_parent("mom", "VeryLongPass123")
    kid = create_child(p.family, "oldkid", "Тест-Ребёнок", pin="7351")
    c = Client()
    login(c, "oldkid", "7351")
    r = c.post(reverse("cabinet_account"), {"action": "password", "old": "7351", "new1": "oldkid-pass", "new2": "oldkid-pass"})
    assert r.status_code == 200
    kid.refresh_from_db()
    assert kid.pin_hash == "" and kid.user.has_usable_password()
    assert login(Client(), "oldkid", "7351").status_code == 200
    assert login(Client(), "oldkid", "oldkid-pass").status_code == 302


def test_two_children_isolated(kids):
    """Два самостоятельно зарегистрированных ребёнка не видят друг друга ни на входе, ни в кабинете."""
    a, b = kids
    ca, cb = Client(), Client()
    login(ca, "anya", "pass1")
    login(cb, "borya", "pass2")
    assert a.family_id != b.family_id
    for c, me, other in ((ca, a, b), (cb, b, a)):
        for url in (reverse("home"), reverse("cabinet"), reverse("cabinet_account"), reverse("child_start")):
            r = c.get(url, follow=True)
            assert r.status_code == 200
            assert other.display_name not in r.content.decode(), url
            assert other.user.username not in r.content.decode(), url
    # чужим паролем не войти
    assert login(Client(), "anya", "pass2").status_code == 200
    assert login(Client(), "borya", "pass1").status_code == 200


def test_login_page_offers_register_and_forgot(db):
    html = Client().get(reverse("child_start")).content.decode()
    assert reverse("child_register") in html and reverse("forgot_password") in html
    assert "Логин, почта или телефон" in html


def test_cabinet_account_requires_child(kids):
    r = Client().get(reverse("cabinet_account"))
    assert r.status_code == 302 and r.url == reverse("child_start")
