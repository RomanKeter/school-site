from django import forms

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
        help_text="Ребёнок вводит этот код после нажатия на аватарку.",
        widget=forms.TextInput(attrs={"inputmode": "numeric", "pattern": "[0-9]{4}", "autocomplete": "off"}),
    )

    def clean_pin(self):
        pin = (self.cleaned_data.get("pin") or "").strip()
        if len(pin) != 4 or not pin.isdigit():
            raise forms.ValidationError("Нужно ровно 4 цифры.")
        return pin
