"""Выгрузка всех уроков в JSON для сборки автономного приложения (android/prepare_assets.sh)."""
import json
from pathlib import Path

from django.core.management.base import BaseCommand

from apps.content.models import Unit
from apps.learning import offline


class Command(BaseCommand):
    help = "Пишет library-<класс>.json и index.json с уроками для APK"

    def add_arguments(self, parser):
        parser.add_argument("out_dir")

    def handle(self, out_dir, **opts):
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        grades = sorted(set(Unit.objects.filter(status="published").values_list("grade", flat=True)))
        index = {"version": offline.library_version(), "grades": [], "generated_at": ""}
        for g in grades:
            lib = offline.build_library(grade=g)
            lib.pop("assets", None)
            raw = json.dumps(lib, ensure_ascii=False, separators=(",", ":"))
            (out / f"library-{g}.json").write_text(raw, encoding="utf-8")
            index["grades"].append(g)
            index["generated_at"] = lib["generated_at"]
            self.stdout.write(f"класс {g}: {lib['counts']['exercises']} заданий, {len(raw.encode())} байт")
        (out / "index.json").write_text(json.dumps(index), encoding="utf-8")
