"""Опубликовать курс математики из уже подготовленного каталога учебника (catalog.json), без PDF.

Нужна для сборки Android-приложения: во временной базе курс берётся из каталога, который
создал import_math_textbook на сервере. На боевой базе не нужна (import_math_textbook публикует сам).
"""
from django.core.management.base import BaseCommand, CommandError

from apps.content.math_textbook import catalog
from apps.content.textbook_course import publish_course


class Command(BaseCommand):
    help = "Публикует курс математики из каталога MATH_TEXTBOOK_ROOT/catalog.json"

    def handle(self, **opts):
        book = catalog()
        if not book:
            raise CommandError("Нет catalog.json в MATH_TEXTBOOK_ROOT")
        publish_course(book)
        self.stdout.write(self.style.SUCCESS(f"Опубликовано: {len(book['lessons'])} уроков"))
