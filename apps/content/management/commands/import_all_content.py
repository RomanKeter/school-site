"""Импорт всего контента 5 класса (математика, английский, русский, белорусский, «Человек и мир») БЕЗ создания пользователей.

В отличие от seed_demo не создаёт демо-семью и пароли — безопасно для боевой БД:
    python manage.py import_all_content [--dry-run]
Существующие юниты/навыки/задания обновляются по ключам (--update), прогресс детей не трогается.
--dry-run: всё в одной транзакции, в конце откат.
"""
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.rewards.badges import seed_badges

from apps.content.textbook_course import course_active

from .seed_demo import ALL_CONTENT_FILES, MATH_FILES, SAMPLES


class _Rollback(Exception):
    pass


class Command(BaseCommand):
    help = "Импорт всего контента из content_samples без создания пользователей"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, dry_run=False, **kw):
        try:
            with transaction.atomic():
                seed_badges()
                # Курс математики заменён учебником (import_math_textbook): старые файлы математики не возвращаем.
                skip_math = course_active()
                for name in ALL_CONTENT_FILES:
                    if skip_math and name in MATH_FILES:
                        self.stdout.write(f"{name}: пропущен (математика по учебнику)")
                        continue
                    self.stdout.write(f"{name}: ", ending="")
                    call_command("import_content", str(SAMPLES / name), update=True, stdout=self.stdout)
                if dry_run:
                    raise _Rollback()
        except _Rollback:
            self.stdout.write(self.style.WARNING("dry-run: ошибок нет, изменения откатены."))
            return
        self.stdout.write(self.style.SUCCESS(f"Импортировано файлов: {len(ALL_CONTENT_FILES)}"))
