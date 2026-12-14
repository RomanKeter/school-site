from django.db import migrations


def seed(apps, schema_editor):
    from apps.glossary.sync import sync

    sync(apps.get_model("glossary", "Term"), update=False)  # только добавляет недостающие


class Migration(migrations.Migration):
    dependencies = [("glossary", "0001_term")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
