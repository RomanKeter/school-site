"""Integration with real Django forms and a separate child browser session."""
import os
from pathlib import Path

import pytest
from django.urls import reverse
from playwright.sync_api import sync_playwright

from tests.test_pop import _chrome_kwargs


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width,height", [(360, 800), (1440, 900)])
def test_family_browser_restore(family, live_server, width, height):
    parent, child = family
    child.pin_hash = ""
    child.save(update_fields=["pin_hash"])
    page_url = live_server.url + reverse("parent_settings") + f"?child={child.pk}"
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**_chrome_kwargs())
        page = browser.new_page(viewport={"width": width, "height": height}, has_touch=width < 600)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(5000)
        page.goto(live_server.url + reverse("parent_login"))
        page.fill("input[name=username]", parent.user.username)
        page.fill("input[name=password]", "VeryLongPass123")
        page.get_by_role("button", name="Войти", exact=True).click()
        page.goto(page_url)
        page.wait_for_selector("input[name=parent_password]")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        previous_bottom = 0
        for caption in ("Ваш пароль родителя", "Новый пароль ребёнка", "Повторите новый пароль"):
            field = page.get_by_label(caption, exact=True)
            label = field.locator("..").bounding_box()
            box = field.bounding_box()
            assert label["y"] >= previous_bottom
            assert box["y"] >= label["y"] + 16
            assert abs(label["x"] - box["x"]) <= 1
            assert box["x"] + box["width"] <= width
            previous_bottom = box["y"] + box["height"]
        if os.environ.get("RECOVERY_PROOF_DIR"):
            path = Path(os.environ["RECOVERY_PROOF_DIR"]) / f"restore-{width}.png"
            page.screenshot(path=path)
        page.fill("input[name=parent_password]", "VeryLongPass123")
        page.fill("input[name=new1]", "School-Demo-765")
        page.fill("input[name=new2]", "School-Demo-765")
        page.get_by_role("button", name="Восстановить вход").click()
        page.get_by_text("Вход восстановлен.", exact=False).wait_for()
        assert page.locator("input[name=parent_password]").count() == 0
        student = browser.new_page(viewport={"width": width, "height": height})
        student.on("pageerror", lambda exc: errors.append(str(exc)))
        student.goto(live_server.url + reverse("child_start"))
        student.fill("input[name=login]", child.user.username)
        student.fill("input[name=password]", "School-Demo-765")
        student.get_by_role("button", name="Войти", exact=True).click()
        student.wait_for_url(live_server.url + reverse("home"), timeout=5000)
        assert not errors
        browser.close()
