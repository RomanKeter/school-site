from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0005_avatar_image"),
    ]

    operations = [
        migrations.CreateModel(
            name="ChildDevice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("token_hash", models.CharField("хэш токена", max_length=64, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("last_used_at", models.DateTimeField(auto_now_add=True)),
                ("user_agent", models.CharField(max_length=200, blank=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("child", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="devices",
                    to="accounts.childprofile",
                )),
            ],
            options={
                "verbose_name": "устройство ребёнка",
                "verbose_name_plural": "устройства детей",
            },
        ),
        migrations.AddIndex(
            model_name="childdevice",
            index=models.Index(fields=["child", "revoked_at"], name="accounts_ch_child_i_cbbed9_idx"),
        ),
    ]
