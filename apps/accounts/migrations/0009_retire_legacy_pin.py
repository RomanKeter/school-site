"""Invalidate the shared backfill from 0003 without changing historical migrations."""
from django.contrib.auth.hashers import check_password, is_password_usable, make_password
from django.db import migrations
from django.db.migrations.recorder import MigrationRecorder
from django.db.models import Q
from django.utils import timezone


def retire_backfill(apps, schema_editor):
    db = schema_editor.connection.alias
    Child = apps.get_model("accounts", "ChildProfile")
    Device = apps.get_model("accounts", "ChildDevice")
    User = apps.get_model("accounts", "User")
    applied = MigrationRecorder(schema_editor.connection).migration_qs.get(
        app="accounts", name="0003_child_pin"
    ).applied
    # Picture credentials identify pre-PIN profiles even after a database transfer.
    old = (Child.objects.using(db).filter(user__role="child")
           .filter(~Q(picture_password_hash="") | Q(user__date_joined__lte=applied))
           .exclude(pin_hash="").select_related("user").order_by("pk"))
    # 0003 stored one salted value for the entire backfill. Verify each distinct
    # value only once. Never infer a backfill solely from a date or duplicate hash.
    seen = {}
    for child in old.iterator(chunk_size=100):
        encoded = child.pin_hash
        if encoded not in seen:
            seen[encoded] = check_password("1234", encoded)  # retired public default from 0003
        if not seen[encoded]:
            continue
        changed = Child.objects.using(db).filter(pk=child.pk, pin_hash=encoded).update(pin_hash="")
        if not changed:
            continue
        # Rotate the unusable password marker to invalidate old Django sessions.
        # Never replace an independently set working password.
        password = child.user.password
        if not password or not is_password_usable(password):
            User.objects.using(db).filter(pk=child.user_id, password=password).update(password=make_password(None))
        Device.objects.using(db).filter(child_id=child.pk, revoked_at__isnull=True).update(revoked_at=timezone.now())


class Migration(migrations.Migration):
    dependencies = [("accounts", "0008_child_email_phone")]
    # Rolling back code must never restore the shared credential.
    operations = [migrations.RunPython(retire_backfill, migrations.RunPython.noop)]
