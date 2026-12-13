import re

import pytest
from django.core import mail
from django.urls import reverse

from apps.accounts.models import ChildDevice, ChildProfile, User
from apps.accounts.services import create_child, create_parent
from apps.learning.models import Attempt

UA = "MasyaApp/1.0"


def pclient(client, username="parent1", pw="VeryLongPass123"):
    assert client.login(username=username, password=pw)
    return client


def test_parent_deletes_own_child_with_confirmation(client, family):
    parent, child = family
    uid = child.user_id
    pclient(client)
    url = reverse("child_delete", args=[child.pk])
    assert client.get(url).status_code == 200
    r = client.post(url, {"confirm_name": "не то"})
    assert ChildProfile.objects.filter(pk=child.pk).exists()
    r = client.post(url, {"confirm_name": "аня"})
    assert r.status_code == 302
    assert not ChildProfile.objects.filter(pk=child.pk).exists()
    assert not User.objects.filter(pk=uid).exists()


def test_delete_cascades_devices_and_avatar(client, family, settings, tmp_path):
    from django.core.files.base import ContentFile
    settings.MEDIA_ROOT = tmp_path
    parent, child = family
    child.avatar_image.save("a.png", ContentFile(b"x"), save=True)
    path = child.avatar_image.path
    ChildDevice.objects.create(child=child, token_hash="h" * 64)
    pclient(client)
    client.post(reverse("child_delete", args=[child.pk]), {"confirm_name": "Аня"})
    assert not ChildDevice.objects.exists()
    import os
    assert not os.path.exists(path)


def test_family_isolation(client, family):
    parent, child = family
    other = create_parent("other", "OtherLongPass123", family_name="Б")
    kid2 = create_child(other.family, "kid2", "Боря")
    pclient(client)
    assert client.get(reverse("child_delete", args=[kid2.pk])).status_code == 404
    assert client.post(reverse("child_delete", args=[kid2.pk]), {"confirm_name": "Боря"}).status_code == 404
    assert client.post(reverse("child_unlink_device", args=[kid2.pk])).status_code == 404
    assert ChildProfile.objects.filter(pk=kid2.pk).exists()


def test_child_cannot_delete(client, family):
    parent, child = family
    client.force_login(child.user)
    assert client.post(reverse("child_delete", args=[child.pk]), {"confirm_name": "Аня"}).status_code == 404
    assert ChildProfile.objects.filter(pk=child.pk).exists()


def test_anonymous_redirected(client, family):
    parent, child = family
    r = client.post(reverse("child_delete", args=[child.pk]), {"confirm_name": "Аня"})
    assert r.status_code == 302 and "login" in r["Location"]
    assert ChildProfile.objects.filter(pk=child.pk).exists()


def test_unlink_device_revokes(client, family):
    parent, child = family
    ChildDevice.objects.create(child=child, token_hash="a" * 64)
    pclient(client)
    r = client.post(reverse("child_unlink_device", args=[child.pk]))
    assert r.status_code == 302
    assert not ChildDevice.objects.filter(child=child, revoked_at__isnull=True).exists()
    assert ChildProfile.objects.filter(pk=child.pk).exists()  # данные целы


def test_inactive_child_cannot_log_in(client, family):
    parent, child = family
    child.user.is_active = False
    child.user.save()
    assert "Аня" not in client.get(reverse("child_start")).content.decode()
    assert client.post(reverse("child_start"), {"login": child.user.username, "password": "1234"}).status_code == 200
    assert "_auth_user_id" not in client.session


# ---- забыл пароль -----------------------------------------------------------------

@pytest.fixture
def parent_email(db):
    return create_parent("mama", "VeryLongPass123", email="mama@example.com", family_name="М")


def test_forgot_is_honest_and_sends_nothing(client, parent_email):
    """D-1200: письма не уходят (почтовые порты закрыты) — страница честно говорит про администратора."""
    html = client.get(reverse("forgot_password")).content.decode()
    assert "администратор" in html and "отправили" not in html
    r = client.post(reverse("forgot_password"), {"email": "mama@example.com"})
    assert r.status_code == 200 and len(mail.outbox) == 0 and "администратор" in r.content.decode()


def test_forgot_ignores_child_and_bad_token(client, family, parent_email):
    r = client.get(reverse("password_reset_confirm", args=["MQ", "bad-token"]))
    assert r.status_code == 400
    child = family[1]
    child.user.email = "kid@example.com"
    child.user.save()
    client.post(reverse("forgot_password"), {"email": "kid@example.com"})
    assert len(mail.outbox) == 0


def test_forgot_survives_mail_failure(client, parent_email, settings):
    settings.EMAIL_BACKEND = "tests.test_account_mgmt.Boom"
    r = client.post(reverse("forgot_password"), {"email": "mama@example.com"})
    assert r.status_code == 200


from django.core.mail.backends.base import BaseEmailBackend  # noqa: E402


class Boom(BaseEmailBackend):
    def send_messages(self, msgs):
        raise OSError("smtp down")
