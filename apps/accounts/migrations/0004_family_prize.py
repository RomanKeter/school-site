from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_child_pin"),
    ]

    operations = [
        migrations.AddField(
            model_name="childsettings",
            name="prize_title",
            field=models.CharField("семейный приз", max_length=80, blank=True),
        ),
        migrations.AddField(
            model_name="childsettings",
            name="prize_stars",
            field=models.PositiveIntegerField("звёзд для приза", blank=True, null=True),
        ),
    ]
