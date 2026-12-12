import hashlib
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from apps.content.academy_import import import_pack
from apps.content.models import Subject


class Command(BaseCommand):
    help = "Check a private RC1 package. Writes drafts only with --apply. Never publishes."

    def add_arguments(self, parser):
        parser.add_argument("pack", type=Path)
        parser.add_argument("--sha256", required=True, help="Digest of the reviewed JSON")
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true")
        mode.add_argument("--apply", action="store_true")

    def handle(self, pack, sha256, apply, **kwargs):
        try:
            if not pack.is_file() or pack.stat().st_size > 512000:
                raise CommandError("Expected a JSON file of at most 512000 bytes")
            content = pack.read_bytes()
            if hashlib.sha256(content).hexdigest() != sha256:
                raise CommandError("Reviewed package hash mismatch")
            count = import_pack(json.loads(content), dry_run=not apply)
        except (ValueError, KeyError, TypeError, RecursionError, OSError, IntegrityError, Subject.DoesNotExist) as exc:
            raise CommandError("Check the math catalog, private package and edition. No changes applied.") from exc
        self.stdout.write(f"{'draft' if apply else 'dry-run'}: {count} new revisions")
