"""DEF-04. Isolated synthetic families only."""
from io import StringIO

import pytest
from django.contrib.auth.hashers import make_password
from django.core.management import CommandError, call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client
from django.urls import reverse

from apps.accounts.models import ChildDevice, ChildProfile
from apps.accounts.services import create_child, create_parent


@pytest.mark.django_db(transaction=True)
def test_upgrade_from_picture_login():
    manager = MigrationExecutor(connection)
    latest = manager.loader.graph.leaf_nodes()
    target = [("accounts", "0002_weekly_telegram")]
    intermediate = [("accounts", "0008_child_email_phone")]
    try:
        manager.migrate(target)
        models = manager.loader.project_state(target).apps
        family = models.get_model("accounts", "Family").objects.create(name="Migration fixture")
        user = models.get_model("accounts", "User").objects.create(
            username="old-synthetic", role="child", password=make_password(None))
        old = models.get_model("accounts", "ChildProfile").objects.create(
            family_id=family.pk, user_id=user.pk, display_name="Ученик", picture_password_hash=make_password(None))
        manager = MigrationExecutor(connection)
        manager.migrate(intermediate)
        with pytest.raises(CommandError, match="0009"):
            call_command("audit_child_access", stdout=StringIO())
        old_id = old.pk
        child = ChildProfile.objects.get(pk=old_id)
        seeded = child.pin_hash
        assert seeded
        initial_session_hash = child.user.get_session_auth_hash()
        device = ChildDevice.objects.create(child=child, token_hash="a" * 64)
        other = create_child(child.family, "personal-old", "Тест", pin="6719")
        other.picture_password_hash = make_password(None)
        other.save(update_fields=["picture_password_hash"])
        unaffected = other.pin_hash
        newer = create_child(child.family, "personal-new", "Новый", pin="7351")
        device2 = ChildDevice.objects.create(child=newer, token_hash="b" * 64)
    finally:
        MigrationExecutor(connection).migrate(latest)
    child = ChildProfile.objects.select_related("user").get(pk=old_id)
    assert (child.family_id, child.user_id) == (family.pk, user.pk)
    assert not child.pin_hash, "Migrated placeholder must be retired"
    assert not child.user.has_usable_password()
    assert child.user.get_session_auth_hash() != initial_session_hash
    device.refresh_from_db()
    assert device.revoked_at
    device2.refresh_from_db()
    assert not device2.revoked_at
    other.refresh_from_db()
    newer.refresh_from_db()
    assert other.pin_hash == unaffected and other.check_pin("6719") and newer.check_pin("7351")


@pytest.fixture
def waiting(family):
    parent, child = family
    child.pin_hash = ""
    child.save(update_fields=["pin_hash"])
    return parent, child


def recovery_url(child):
    return reverse("child_recovery", args=[child.pk])


def payload():
    return {"parent_password": "VeryLongPass123", "new1": "Private-Family-512",
            "new2": "Private-Family-512"}


def test_only_verified_parent_can_recover(waiting, client):
    parent, child = waiting
    url = recovery_url(child)
    assert client.post(url, payload()).status_code == 302
    other = create_parent("not-family", "VeryLongPass123")
    client.force_login(other.user)
    assert client.post(url, payload()).status_code == 404
    client.force_login(child.user)
    assert client.post(url, payload()).status_code == 404
    client.force_login(parent.user)
    assert client.get(url).status_code == 405
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(parent.user)
    assert csrf.post(url, payload()).status_code == 403
    for changes in ({"new1": "x", "new2": "x"}, {"new2": "wrong"}, {"parent_password": "wrong"}):
        res = client.post(url, dict(payload(), **changes), follow=True)
        assert payload()["new1"] not in res.content.decode()
        assert payload()["parent_password"] not in res.content.decode()
        child.refresh_from_db()
        assert not child.user.has_usable_password() and not child.pin_hash
    device = ChildDevice.objects.create(child=child, token_hash="f" * 64)
    previous_pk = child.settings.pk
    page = client.get(reverse("parent_settings"), {"child": child.pk})
    assert url in page.content.decode() and child.user.username in page.content.decode()
    assert client.post(url, payload()).status_code == 302
    device.refresh_from_db()
    assert device.revoked_at
    child.refresh_from_db()
    assert child.check_secret(payload()["new1"]) and child.settings.pk == previous_pk
    assert client.post(url, payload()).status_code == 404
    login = {"login": child.user.username, "password": payload()["new1"]}
    assert Client().post(reverse("child_start"), login).status_code == 302
    assert Client().post(reverse("app_login"), login, content_type="application/json").json()["ok"]


def test_recovery_does_not_change_limits_or_leak_data(waiting, client):
    parent, child = waiting
    existing = child.settings.daily_limit_min
    client.force_login(parent.user)
    client.post(reverse("parent_settings") + f"?child={child.pk}", {"pin": "8912", "daily_limit_min": "0"})
    child.refresh_from_db()
    assert not child.pin_hash and child.settings.daily_limit_min == existing
    report = StringIO()
    call_command("audit_child_access", stdout=report)
    text = report.getvalue()
    with pytest.raises(CommandError, match="индивидуального"):
        call_command("audit_child_access", require_ready=True, stdout=StringIO())
    assert "pending=1" in text and "without_parent=0" in text
    assert child.user.username not in text and child.display_name not in text
    client.post(recovery_url(child), payload())
    report = StringIO()
    call_command("audit_child_access", stdout=report)
    assert "pending=0" in report.getvalue()

def test_no_parent_report_and_rate_limit(waiting, client):
    parent, child = waiting
    client.force_login(parent.user)
    url = recovery_url(child)
    for _ in range(5):
        client.post(url, dict(payload(), parent_password="invalid"))
    assert "пять минут" in client.post(url, payload(), follow=True).content.decode()
    child.refresh_from_db()
    assert child.needs_login_setup
    parent.user.is_active = False
    parent.user.save(update_fields=["is_active"])
    report = StringIO()
    call_command("audit_child_access", stdout=report)
    assert "pending=1 without_parent=1" in report.getvalue()
