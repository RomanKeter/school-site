"""Сценарий «переходы между заданиями»: считает нажатия и снимает экраны (390px).
Запуск: DJANGO_SQLITE_PATH=... python tests/e2e_flow.py BASE_URL OUT_DIR TAG [wrong]
Сервер должен работать на том же sqlite (демо-данные, не боевые)."""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from playwright.sync_api import sync_playwright  # noqa: E402

from apps.accounts.models import ChildProfile  # noqa: E402
from apps.accounts.utils import local_today  # noqa: E402
from apps.content.models import Exercise  # noqa: E402
from apps.learning.models import Block  # noqa: E402
from apps.missions.models import DailyMission  # noqa: E402

BASE, OUT, TAG = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
MODE = sys.argv[4] if len(sys.argv) > 4 else "correct"
OUT.mkdir(parents=True, exist_ok=True)

kid = ChildProfile.objects.get(user__username="alesya")
kid.settings.quiet_from = kid.settings.quiet_to
kid.settings.save()
DailyMission.objects.filter(child=kid).delete()
Block.objects.filter(child=kid).delete()
today = local_today(kid.family)
m = DailyMission.objects.create(child=kid, date=today, status="in_progress")
sc = list(Exercise.objects.filter(type="single_choice", status="published", skill__topic__unit__subject__code="math").order_by("id")[:40])
ni = list(Exercise.objects.filter(type="number_input", status="published", skill__topic__unit__subject__code="math").order_by("id")[:3])
skill = sc[0].skill
Block.objects.create(child=kid, mission=m, order=0, kind="warmup", title="Разминка", subject_code="math",
                     queue=[{"t": "ex", "id": sc[0].id}, {"t": "ex", "id": sc[1].id}])
Block.objects.create(child=kid, mission=m, order=1, kind="lesson", title="Урок", subject_code="math", skill=skill,
                     queue=[{"t": "worked", "skill": skill.id}, {"t": "ex", "id": sc[2].id, "stage": "guided"},
                            {"t": "ex", "id": ni[0].id, "stage": "guided"}], meta={"level": 1})
Block.objects.create(child=kid, mission=m, order=2, kind="surprise", title="Сюрприз", queue=[{"t": "celebrate"}])

clicks = {"n": 0}
log = []  # (событие, нажатий всего)


def click(page, sel):
    clicks["n"] += 1
    page.click(sel)


with sync_playwright() as p:
    br = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]) if os.path.exists("/usr/bin/google-chrome") else p.chromium.launch()
    ctx = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, locale="ru-RU")
    ctx.set_default_timeout(8000)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(f"{BASE}/start/")
    page.click(f"text={kid.display_name}")
    page.wait_for_selector("#pinform")
    for d in "1234":
        page.click(f"#pinform [data-digit='{d}'], #pinform button:text-is('{d}')")
    page.wait_for_url(re.compile(r".*/(home|)$|.*/$"), timeout=8000)
    first = Block.objects.filter(mission=m).order_by("order").first()
    page.goto(f"{BASE}/play/{first.id}/")
    shots = 0
    seen_wrong_shot = False
    for step in range(30):
        page.wait_for_load_state("domcontentloaded")
        url = page.url
        if page.query_selector("#worked"):
            n0 = clicks["n"]
            while not page.is_visible("#worked-go"):
                click(page, "#worked-more")
            click(page, "#worked-go")
            log.append(("worked page: steps to pass", clicks["n"] - n0))
            continue
        form = page.query_selector("form.taskform")
        if form:
            hx = form.get_attribute("hx-post")
            exid = int(re.search(r"/ex/(\d+)/check/", hx).group(1))
            ex = Exercise.objects.get(pk=exid)
            wrong_now = MODE == "wrong" and step == 0
            n_ans0 = clicks["n"]
            log.append((f"exercise {exid} shown ({ex.type})", clicks["n"]))
            for attempt in range(3):
                if ex.type == "single_choice":
                    good = set(ex.answer.get("correct") or [])
                    ids = [o["id"] for o in ex.payload["options"]]
                    pick = ([i for i in ids if i not in good] if wrong_now else [i for i in ids if i in good])[0]
                    click(page, f"[data-choice='{pick}']")
                else:
                    page.fill("input[name=value]", "999999" if wrong_now else str(ex.answer["value"]))
                    click(page, "[data-submit-task]")
                page.wait_for_selector("#feedback .fb")
                if page.get_attribute("#feedback .fb", "data-final") == "1":
                    break
                page.wait_for_timeout(300)
            n_after = clicks["n"]
            ans_clicks = n_after - n_ans0
            fb_ok = "ok" in (page.get_attribute("#feedback .fb", "class") or "")
            tag = "correct" if fb_ok else "wrong"
            if not fb_ok:
                has_next = page.query_selector("#feedback .next") is not None
                has_why = page.query_selector("#feedback [data-why-btn]") is not None
                log.append((f"wrong: buttons Дальше={has_next} Почему так?={has_why}", ans_clicks))
                if (page.query_selector("#feedback [data-why-btn]")) and not seen_wrong_shot:
                    page.screenshot(path=str(OUT / f"{TAG}-wrong-1-buttons.png"), full_page=True)
                    click(page, "[data-why-btn]"); clicks["n"] -= 1  # «Почему так?» — по желанию, в счёт переходов не входит
                    page.wait_for_selector("#why-box", state="visible")
                    page.screenshot(path=str(OUT / f"{TAG}-wrong-2-why.png"), full_page=True)
                    seen_wrong_shot = True
            elif shots < 1:
                page.screenshot(path=str(OUT / f"{TAG}-correct-feedback.png"), full_page=True)
                shots += 1
            # переход к следующему: ждём автопереход, иначе жмём «Дальше»
            n1 = clicks["n"]
            moved = False
            for _ in range(int((3500 if fb_ok else 600) / 100)):
                page.wait_for_timeout(100)
                try:
                    f2 = page.query_selector("form.taskform")
                    if f2 is None or f"/ex/{exid}/" not in (f2.get_attribute("hx-post") or ""):
                        moved = True
                        break
                except Exception:
                    moved = True  # страница как раз перезагружается
                    break
            if not moved:
                click(page, "#feedback .next")
            page.wait_for_load_state("domcontentloaded")
            log.append((f"{tag}: answer clicks={ans_clicks}, extra clicks to reach next screen", clicks["n"] - n1))
            if page.query_selector("form.taskform") and tag == "correct" and not os.environ.get("NOSHOT"):
                pass
            continue
        # итог миссии / что-то иное
        log.append(("final page: " + (page.inner_text("h1")[:40] if page.query_selector("h1") else url), clicks["n"]))
        page.screenshot(path=str(OUT / f"{TAG}-end.png"), full_page=True)
        break
    for k, v in log:
        print(f"{TAG}/{MODE}: {k} -> {v}")
    print("js errors:", errs)
    br.close()
