"""Скриншоты белорусского языка (этап 3, D-800..D-807): плитка, карта, задания, диктант be-BY, кабинет родителя.
Запуск: python tests/e2e_by_screens.py [base_url] [out_dir]
Сервер должен быть запущен, данные — seed_demo (+ demo_progress).
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "../screens")
OUT.mkdir(parents=True, exist_ok=True)
external = []
errors = []

import os, django  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
from apps.accounts.models import ChildProfile  # noqa: E402
from apps.content.models import Exercise  # noqa: E402
from apps.learning.models import Block  # noqa: E402

_kid = ChildProfile.objects.get(user__username="alesya")


def _blk(key):
    e = Exercise.objects.get(external_key=key)
    return Block.objects.create(child=_kid, kind="free", title="Практика", queue=[{"t": "ex", "id": e.id}], meta={"level": 1}).id


B = {"letters": _blk("by.rp.ad.ex1"), "dict": _blk("by.dc.wd.ex1"), "punct": _blk("by.pu.hg.ex1")}

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    ctx = browser.new_context(viewport={"width": 1024, "height": 768}, device_scale_factor=1.5, locale="ru-RU", has_touch=True)
    ctx.set_default_timeout(10000)
    page = ctx.new_page()
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(BASE) and not r.url.startswith("data:") else None)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))

    def shot(name):
        page.screenshot(path=str(OUT / name), full_page=True)
        print("shot", name, flush=True)

    # Родитель делает устройство семейным, затем ребёнок входит по аватарке (D-1100)
    page.goto(f"{BASE}/parent/login/")
    page.fill("input[name=username]", "roman")
    page.fill("input[name=password]", "ChildPass123!")
    page.click("button.btn")
    page.wait_for_url("**/parent/")
    page.click("text=Сделать это устройство семейным")
    page.wait_for_load_state()
    page.click("text=Выход")
    page.wait_for_load_state()

    page.goto(f"{BASE}/start/")
    page.click("text=Алеся")
    page.wait_for_url("**/home/")
    shot("by_01_home_tile.png")

    page.goto(f"{BASE}/map/by/")
    page.wait_for_load_state()
    shot("by_02_map.png")

    page.goto(f"{BASE}/play/{B['letters']}/")
    page.wait_for_selector(".taskform")
    shot("by_03_fill_letters.png")

    page.goto(f"{BASE}/play/{B['punct']}/")
    page.wait_for_selector(".taskform")
    shot("by_04_punctuation.png")

    page.goto(f"{BASE}/play/{B['dict']}/")
    page.wait_for_selector(".taskform")
    shot("by_05_dictation_beBY.png")

    page.goto(f"{BASE}/parent/login/")
    page.fill("input[name=username]", "roman")
    page.fill("input[name=password]", "ChildPass123!")
    page.click("button.btn")
    page.wait_for_url("**/parent/")
    shot("by_06_parent_dashboard.png")

    browser.close()

print("external requests:", len(external), external[:5])
print("js errors:", len(errors), errors[:5])
