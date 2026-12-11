"""Создать демо-семью, бейджи и импортировать демо-контент."""
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand

from apps.accounts.services import create_child, create_parent
from apps.content.models import Subject
from apps.content.textbook_course import course_active
from apps.rewards.badges import seed_badges


# Русский язык, 5 класс РБ: порядок юнитов — по учебной программе (D-206)
RU_FILES = ("ru_repeat.json", "ru_grammar.json", "ru_text.json", "ru_phonetics.json", "ru_orthography.json",
            "ru_orthography2.json", "ru_lexis.json", "ru_dictation.json")
MATH_FILES = (
    "math_divisibility.json", "math_fractions.json",
    "math_naturals.json", "math_divisibility_more.json",
    "math_expressions.json", "math_fractions_more.json",
    "math_fractions_q3.json", "math_geometry.json",
)
EN_FILES = ("en_words.json", "en_program.json")
# Белорусский: порядок — по программе (D-800): повторение, текст, фонетика, лексика, синтаксис, диктанты.
BY_FILES = ("by_repeat.json", "by_text.json", "by_phonetics.json", "by_lexis.json", "by_syntax.json", "by_dictation.json")
# «Человек и мир»: 4 раздела программы 2023 (cim_program.json, D-900) + 2 юнита-дополнения (природа края, безопасность).
CIM_FILES = ("cim_program.json", "cim_nature.json", "cim_safety.json")
ALL_CONTENT_FILES = (*MATH_FILES, *EN_FILES, *RU_FILES, *BY_FILES, *CIM_FILES)
SAMPLES = Path(__file__).resolve().parents[4] / "content_samples"


class Command(BaseCommand):
    help = "seed_demo — родитель roman / ChildPass123!, ребёнок alesya, PIN 1234"

    def handle(self, **kw):
        seed_badges()
        Subject.objects.get_or_create(code="math", defaults={"title": "Математика", "color_token": "math", "icon": "🔢", "order": 1})
        Subject.objects.get_or_create(code="en", defaults={"title": "Английский", "color_token": "en", "icon": "🔤", "order": 2})
        Subject.objects.get_or_create(code="ru", defaults={"title": "Русский язык", "color_token": "ru", "icon": "📝", "order": 3})
        Subject.objects.get_or_create(code="by", defaults={"title": "Белорусский язык", "color_token": "by", "icon": "🌾", "order": 4})
        math_active = course_active()
        for name in ALL_CONTENT_FILES:
            if math_active and name in MATH_FILES:
                continue  # курс математики заменён учебником (import_math_textbook)
            call_command("import_content", str(SAMPLES / name), update=True)
        call_command("seed_feynman")
        call_command("seed_homework")
        call_command("seed_dinner_tips")
        from apps.accounts.models import User
        if not User.objects.filter(username="roman").exists():
            parent = create_parent("roman", "ChildPass123!", email="roman@example.com", family_name="Семья Дацких")
        else:
            parent = User.objects.get(username="roman").parent_profile
        alesya = parent.family.children.filter(user__username="alesya").first()
        if alesya is None:
            create_child(parent.family, "alesya", "Алеся", avatar_code="fox", grade=5, pin="1234")
        else:
            alesya.set_pin("1234")
            alesya.save(update_fields=["pin_hash"])
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@example.com", "AdminPass123!", role="admin")
        self.stdout.write(self.style.SUCCESS(
            "Готово. Родитель: roman / ChildPass123!  Ребёнок: alesya, PIN 1234  Админ: admin / AdminPass123!"
        ))
