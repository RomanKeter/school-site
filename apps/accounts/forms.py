import re

from django import forms
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError

from .models import AVATARS


class ChildLoginNameForm(forms.Form):
    login = forms.CharField(label="Твой логин", max_length=40)


class ChildCreateForm(forms.Form):
    display_name = forms.CharField(label="Имя или прозвище (без фамилии)", max_length=20)
    login = forms.SlugField(label="Короткий логин (латиницей)", max_length=30)
    avatar_code = forms.ChoiceField(label="Аватар", choices=[(c, f"{e} {n}") for c, e, n in AVATARS])
    grade = forms.IntegerField(label="Класс", initial=5, min_value=1, max_value=11)
    pin = forms.CharField(
        label="PIN-код (4 цифры)",
        initial="1234",
        min_length=4,
        max_length=4,
        help_text="Ребёнок входит со своим логином, а этот код вводит вместо пароля (потом сможет сменить его в кабинете).",
        widget=forms.TextInput(attrs={"inputmode": "numeric", "pattern": "[0-9]{4}", "autocomplete": "off"}),
    )

    def clean_pin(self):
        pin = (self.cleaned_data.get("pin") or "").strip()
        if len(pin) != 4 or not pin.isdigit():
            raise forms.ValidationError("Нужно ровно 4 цифры.")
        return pin


class ParentRegisterForm(forms.Form):
    username = forms.CharField(
        label="Логин (латиницей, цифрами, . _ -)", min_length=3, max_length=30,
        error_messages={"required": "Придумайте логин.", "min_length": "Логин слишком короткий — минимум 3 символа.",
                        "max_length": "Логин слишком длинный — максимум 30 символов."},
        widget=forms.TextInput(attrs={"autocomplete": "username", "autocapitalize": "none", "autocorrect": "off"}),
    )
    email = forms.EmailField(label="Почта (по желанию)", required=False,
                             error_messages={"invalid": "Похоже, в адресе почты ошибка."},
                             widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    family_name = forms.CharField(label="Название семьи (по желанию)", max_length=60, required=False)
    password1 = forms.CharField(
        label="Пароль (не короче 4 символов)", strip=False,
        error_messages={"required": "Придумайте пароль."},
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label="Пароль ещё раз", strip=False,
        error_messages={"required": "Повторите пароль."},
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    website = forms.CharField(required=False, widget=forms.HiddenInput)  # приманка для ботов

    def clean_username(self):
        from .models import User

        u = (self.cleaned_data.get("username") or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", u):
            raise ValidationError("Логин: только латинские буквы, цифры и знаки . _ - (без пробелов).")
        if User.objects.filter(username__iexact=u).exists():
            raise ValidationError("Такой логин уже занят. Придумайте другой.")
        return u

    def clean(self):
        cd = super().clean()
        p1, p2 = cd.get("password1"), cd.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Пароли не совпадают.")
        elif p1:
            try:
                password_validation.validate_password(p1)
            except ValidationError:
                self.add_error("password1", "Пароль слишком короткий — нужно минимум 4 символа.")
        if cd.get("website"):
            raise ValidationError("Не удалось создать аккаунт.")
        return cd


class ForgotForm(forms.Form):
    email = forms.EmailField(label="Почта, указанная при регистрации", max_length=254)


class ChildRegisterForm(forms.Form):
    """Регистрация ребёнка без родителя и без почты (D-1200)."""

    display_name = forms.CharField(
        label="Как тебя зовут (имя или прозвище, без фамилии)", max_length=20,
        error_messages={"required": "Напиши своё имя или прозвище.", "max_length": "Имя — не длиннее 20 букв."},
        widget=forms.TextInput(attrs={"autocomplete": "nickname", "placeholder": "например, Яна"}),
    )
    login = forms.CharField(
        label="Придумай логин (латиницей)", max_length=30,
        error_messages={"required": "Придумай логин."},
        widget=forms.TextInput(attrs={"autocomplete": "username", "autocapitalize": "none", "autocorrect": "off",
                                      "spellcheck": "false", "placeholder": "например, yana2014"}),
    )
    password1 = forms.CharField(
        label="Придумай пароль (не короче 4 символов)", strip=False, max_length=128,
        error_messages={"required": "Придумай пароль."},
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label="Пароль ещё раз", strip=False, max_length=128,
        error_messages={"required": "Повтори пароль."},
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    avatar_code = forms.ChoiceField(label="Аватар", required=False, choices=[(c, n) for c, _, n in AVATARS])
    website = forms.CharField(required=False, widget=forms.HiddenInput)  # приманка для ботов

    def clean_display_name(self):
        n = " ".join((self.cleaned_data.get("display_name") or "").split())
        if not n:
            raise ValidationError("Напиши своё имя или прозвище.")
        return n

    def clean_login(self):
        from .identity import ContactError, validate_login

        try:
            return validate_login(self.cleaned_data.get("login"))
        except ContactError as e:
            raise ValidationError(str(e))

    def clean(self):
        cd = super().clean()
        p1, p2 = cd.get("password1"), cd.get("password2")
        if p1 and len(p1) < 4:
            self.add_error("password1", "Пароль слишком короткий — нужно минимум 4 символа.")
        elif p1 and p2 is not None and p2 != "" and p1 != p2:
            self.add_error("password2", "Пароли не совпадают.")
        elif p1:
            try:
                password_validation.validate_password(p1)
            except ValidationError:
                self.add_error("password1", "Пароль слишком короткий — нужно минимум 4 символа.")
        if not cd.get("avatar_code"):
            cd["avatar_code"] = "fox"
        if cd.get("website"):
            raise ValidationError("Не удалось создать аккаунт.")
        return cd
