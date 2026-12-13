from django.db import transaction

from .models import ChildProfile, ChildSettings, Family, ParentProfile, User


@transaction.atomic
def create_parent(username, password, email="", family_name=None):
    user = User.objects.create_user(username=username, password=password, email=email, role="parent")
    family = Family.objects.create(name=family_name or f"Семья {username}")
    ParentProfile.objects.create(user=user, family=family)
    return user.parent_profile


def child_username(family, login):
    """Внутреннее имя пользователя ребёнка, уникальное во всём сервисе: логины разных семей не пересекаются."""
    return f"c{family.pk}_{login.lower()}"


@transaction.atomic
def create_child(family, login, display_name, avatar_code="fox", grade=5, pin="1234", scoped=False):
    uname = child_username(family, login) if scoped else login.lower()
    user = User.objects.create_user(username=uname, role="child")
    user.set_unusable_password()
    user.save()
    child = ChildProfile(user=user, family=family, display_name=display_name, avatar_code=avatar_code, grade=grade)
    child.set_pin(pin)
    child.save()
    ChildSettings.objects.create(child=child)
    return child


MAX_NAME = 20


@transaction.atomic
def register_child(login, password, display_name, avatar_code="fox", grade=5):
    """Ребёнок регистрируется сам (D-1200): своё пространство (своя «семья» из одного профиля),
    вход по логину и паролю на любом устройстве. Почта и телефон — потом, в кабинете, по желанию."""
    user = User.objects.create_user(username=login.lower(), password=password, role="child")
    family = Family.objects.create(name=f"Пространство {login.lower()}")
    child = ChildProfile.objects.create(user=user, family=family, display_name=display_name[:MAX_NAME],
                                        avatar_code=avatar_code, grade=grade)
    ChildSettings.objects.create(child=child)
    return child
