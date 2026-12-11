from django.contrib.auth.hashers import make_password
from django.db import migrations, models


def backfill_pins(apps, schema_editor):
    ChildProfile = apps.get_model("accounts", "ChildProfile")
    hashed = make_password("1234")
    ChildProfile.objects.filter(pin_hash="").update(pin_hash=hashed)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_weekly_telegram"),
    ]

    operations = [
        migrations.AddField(
            model_name="childprofile",
            name="pin_hash",
            field=models.CharField(blank=True, max_length=256),
        ),
        migrations.RunPython(backfill_pins, migrations.RunPython.noop),
    ]
