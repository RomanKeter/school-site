from django.core.management.base import BaseCommand

from apps.glossary.sync import sync


class Command(BaseCommand):
    help = "Добавить недостающие термины словарика и обновить тексты существующих."

    def handle(self, *args, **opts):
        created, updated = sync(update=True)
        self.stdout.write(f"Терминов добавлено: {created}, обновлено: {updated}")
