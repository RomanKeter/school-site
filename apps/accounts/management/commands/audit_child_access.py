"""Read-only aggregate for the migration and recovery runbook."""
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.db.models import Exists, OuterRef

from apps.accounts.models import ChildProfile, ParentProfile


class Command(BaseCommand):
    help = "Проверка детских профилей после accounts.0009. Только сводные числа."

    def add_arguments(self, parser):
        parser.add_argument("--require-ready", action="store_true")

    def handle(self, *args, **options):
        applied = MigrationRecorder(connection).applied_migrations()
        if ("accounts", "0009_retire_legacy_pin") not in applied:
            raise CommandError("Сначала проверьте перенос accounts.0009 на закрытой копии.")
        parents = ParentProfile.objects.filter(family_id=OuterRef("family_id"),
                                               user__role="parent", user__is_active=True)
        profiles = (ChildProfile.objects.filter(user__role="child", user__is_active=True, pin_hash="")
                    .select_related("user").annotate(has_parent=Exists(parents)))
        pending = without_parent = 0
        for child in profiles.iterator(chunk_size=100):
            if child.needs_login_setup:
                pending += 1
                without_parent += int(not child.has_parent)
        self.stdout.write(f"pending={pending} without_parent={without_parent}")
        if pending and options["require_ready"]:
            raise CommandError("Есть профили без индивидуального входа.")
