from django.db import migrations, models


def fill_codes(apps, schema_editor):
    from apps.accounts.models import make_family_code

    Family = apps.get_model("accounts", "Family")
    used = set()
    for f in Family.objects.filter(code__isnull=True):
        c = make_family_code()
        while c in used:
            c = make_family_code()
        used.add(c)
        f.code = c
        f.save(update_fields=["code"])


class Migration(migrations.Migration):
    dependencies = [("accounts", "0006_child_device")]
    operations = [
        migrations.AddField("family", "code", models.CharField("код семьи", max_length=8, null=True, blank=True, editable=False, unique=True)),
        migrations.RunPython(fill_codes, migrations.RunPython.noop),
    ]
