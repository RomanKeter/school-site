from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("rewards", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="streak",
            name="welcome_date",
            field=models.DateField(blank=True, null=True, verbose_name="день возвращения"),
        ),
    ]
