import datetime as dt

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    ROLE_CHOICES = [
        ("parent", "Родитель"),
        ("child", "Ребёнок"),
        ("admin", "Администратор"),
        ("editor", "Редактор контента"),
    ]
    role = models.CharField("роль", max_length=10, choices=ROLE_CHOICES, default="parent")

    @property
    def is_child(self):
        return self.role == "child"

    @property
    def is_parent(self):
        return self.role in ("parent", "admin") and hasattr(self, "parent_profile")


FAMILY_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # без похожих символов (0/O, 1/I)


def make_family_code():
    import secrets

    return "".join(secrets.choice(FAMILY_CODE_ALPHABET) for _ in range(6))


class Family(models.Model):
    name = models.CharField("название", max_length=100)
    code = models.CharField("код семьи", max_length=8, unique=True, null=True, blank=True, editable=False)
    timezone = models.CharField(max_length=50, default="Europe/Minsk")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "семья"
        verbose_name_plural = "семьи"

    def save(self, *args, **kwargs):
        if not self.code:
            for _ in range(20):
                c = make_family_code()
                if not Family.objects.filter(code=c).exists():
                    self.code = c
                    break
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class ParentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="parent_profile")
    family = models.ForeignKey(Family, on_delete=models.CASCADE, related_name="parents")
    telegram_chat_id = models.CharField(max_length=40, blank=True)  # этап 2
    weekly_report_format = models.CharField(
        "формат недельного отчёта",
        max_length=8,
        choices=[("text", "текст"), ("image", "картинка"), ("both", "текст и картинка")],
        default="image",
    )

    class Meta:
        verbose_name = "профиль родителя"
        verbose_name_plural = "профили родителей"

    def __str__(self):
        return f"{self.user.username} ({self.family})"


AVATARS = [
    ("fox", "🦊", "Лиса"),
    ("owl", "🦉", "Сова"),
    ("cat", "🐱", "Котик"),
    ("hare", "🐰", "Зайка"),
    ("bear", "🐻", "Мишка"),
    ("stork", "🕊️", "Бусел"),
    ("panda", "🐼", "Панда"),
    ("penguin", "🐧", "Пингвин"),
    ("frog", "🐸", "Лягушонок"),
    ("lion", "🦁", "Львёнок"),
    ("dog", "🐶", "Щенок"),
    ("unicorn", "🦄", "Единорог"),
]
AVATAR_EMOJI = {c: e for c, e, _ in AVATARS}


class ChildProfile(models.Model):
    """FR-AUTH-6: только имя/прозвище и класс. Фамилия, дата рождения НЕ хранятся.
    Фото: только по желанию ребёнка, как аватар 256×256 без метаданных (кабинет)."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="child_profile")
    family = models.ForeignKey(Family, on_delete=models.CASCADE, related_name="children")
    display_name = models.CharField("имя или прозвище", max_length=20)
    grade = models.PositiveSmallIntegerField("класс", default=5)
    avatar_code = models.CharField("аватар", max_length=20, default="fox", choices=[(c, f"{e} {n}") for c, e, n in AVATARS])
    avatar_image = models.ImageField("своё фото-аватар", upload_to="avatars/", blank=True, null=True)
    picture_password_hash = models.CharField(max_length=256, blank=True)
    pin_hash = models.CharField(max_length=256, blank=True)
    # Привязанные почта и телефон (по желанию): ими можно входить вместо логина. Без подтверждения кодом —
    # письма и SMS сервер пока отправлять не умеет. Хранятся нормализованными (почта — строчными, телефон — +цифры).
    email = models.EmailField("почта для входа", max_length=254, unique=True, null=True, blank=True)
    phone = models.CharField("телефон для входа", max_length=20, unique=True, null=True, blank=True)
    font_scale = models.FloatField(default=1.0, choices=[(1.0, "обычный"), (1.15, "крупный"), (1.3, "очень крупный")])
    sound_on = models.BooleanField(default=True)
    reduce_motion = models.BooleanField(default=False)

    class Meta:
        verbose_name = "профиль ребёнка"
        verbose_name_plural = "профили детей"

    def __str__(self):
        return self.display_name

    @property
    def avatar(self):
        return AVATAR_EMOJI.get(self.avatar_code, "🦊")

    @property
    def avatar_url(self):
        """Адрес картинки аватара: своё фото, если загружено, иначе встроенный зверёк."""
        if self.avatar_image:
            return self.avatar_image.url
        from django.templatetags.static import static
        return static(f"img/avatars/{self.avatar_code}.svg")

    @staticmethod
    def _normalize_pin(pin):
        pin = str(pin or "").strip()
        if len(pin) != 4 or not pin.isdigit():
            raise ValueError("PIN — ровно 4 цифры")
        return pin

    def set_pin(self, pin):
        self.pin_hash = make_password(self._normalize_pin(pin))

    def check_pin(self, pin):
        try:
            raw = self._normalize_pin(pin)
        except ValueError:
            return False
        return bool(self.pin_hash) and check_password(raw, self.pin_hash)

    @property
    def needs_login_setup(self):
        return not self.pin_hash and (not self.user.password or not self.user.has_usable_password())

    def check_secret(self, raw):
        """Вход ребёнка: пароль аккаунта или (у старых профилей) прежний PIN из 4 цифр — он работает как пароль."""
        raw = str(raw or "")
        if not raw:
            return False
        u = self.user
        if u.has_usable_password() and u.check_password(raw):
            return True
        return self.check_pin(raw.strip())

    def set_secret(self, raw):
        """Новый пароль ребёнка. Старый PIN после этого больше не подходит."""
        self.user.set_password(raw)
        self.user.save(update_fields=["password"])
        if self.pin_hash:
            self.pin_hash = ""
            self.save(update_fields=["pin_hash"])


class ChildSettings(models.Model):
    """Меняет только родитель (FR-PAR-3)."""

    child = models.OneToOneField(ChildProfile, on_delete=models.CASCADE, related_name="settings")
    daily_limit_min = models.PositiveSmallIntegerField(
        "дневной лимит, мин", default=30, choices=[(15, "15"), (20, "20"), (30, "30"), (45, "45")]
    )
    break_every_min = models.PositiveSmallIntegerField("перерыв каждые, мин", default=15)
    quiet_from = models.TimeField("тихие часы с", default=dt.time(20, 30))
    quiet_to = models.TimeField("тихие часы до", default=dt.time(7, 30))
    days_off = models.JSONField("дни без миссии (0=Пн … 6=Вс)", default=list, blank=True)
    srs_daily_limit = models.PositiveSmallIntegerField("повторений в миссии", default=15)
    en_variant = models.CharField("вариант английского", max_length=2, default="gb", choices=[("gb", "британский"), ("us", "американский")])
    show_transcription = models.BooleanField("показывать транскрипцию", default=True)
    rest_mode_until = models.DateField("режим отдыха до", null=True, blank=True)
    extra_minutes_date = models.DateField(null=True, blank=True)
    extra_minutes = models.PositiveSmallIntegerField(default=0)
    prize_title = models.CharField("семейный приз", max_length=80, blank=True)
    prize_stars = models.PositiveIntegerField("звёзд для приза", null=True, blank=True)

    class Meta:
        verbose_name = "настройки ребёнка"
        verbose_name_plural = "настройки детей"

    def limit_for(self, day):
        extra = self.extra_minutes if self.extra_minutes_date == day else 0
        return self.daily_limit_min + extra


class ChildDevice(models.Model):
    """Долгий вход в приложении: в базе только хэш токена, сырой токен — в cookie телефона."""

    child = models.ForeignKey(ChildProfile, on_delete=models.CASCADE, related_name="devices")
    token_hash = models.CharField("хэш токена", max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(auto_now_add=True)
    user_agent = models.CharField(max_length=200, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "устройство ребёнка"
        verbose_name_plural = "устройства детей"
        indexes = [models.Index(fields=["child", "revoked_at"])]

    def __str__(self):
        return f"{self.child_id} / {self.token_hash[:8]}"
