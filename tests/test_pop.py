"""Анимация и звук нажатия кнопок (pop.css / pop.js)."""
import os
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse


@pytest.mark.django_db
def test_base_includes_pop_assets(client):
    r = client.get(reverse("child_start"))
    assert r.status_code == 200
    html = r.content.decode()
    assert "css/pop.css?v=1" in html
    assert "js/pop.js?v=1" in html


def test_parent_login_includes_pop_assets(client):
    r = client.get(reverse("parent_login"))
    assert r.status_code == 200
    html = r.content.decode()
    assert "css/pop.css?v=1" in html
    assert "js/pop.js?v=1" in html


def test_pop_static_files_exist():
    root = Path(settings.BASE_DIR)
    css = (root / "static/css/pop.css").read_text()
    js = (root / "static/js/pop.js").read_text()
    assert "pop-squish" in css
    assert "prefers-reduced-motion" in css
    assert "AudioContext" in js
    assert "pointerdown" in js
    assert "masya-sound" in js
    assert "data-sound-toggle" in js


def _chrome_kwargs():
    from pathlib import Path as P

    kwargs = {"args": ["--no-sandbox", "--disable-dev-shm-usage"]}
    for candidate in (os.getenv("TEST_BROWSER", ""), "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
        if candidate and P(candidate).is_file():
            kwargs["executable_path"] = candidate
            break
    return kwargs


@pytest.mark.django_db
def test_pop_press_playwright(live_server):
    """Класс pop-press ставится на pointerdown, в том числе на кнопке после HTMX; в консоли нет ошибок."""
    from playwright.sync_api import sync_playwright

    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(**_chrome_kwargs())
        page = browser.new_page()
        page.on("console", lambda m: errors.append(f"console:{m.type}:{m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda exc: errors.append(f"pageerror:{exc}"))
        page.goto(f"{live_server.url}/parent/login/", wait_until="networkidle")

        loaded = page.evaluate(
            """() => ({
              script: !!document.querySelector('script[src*="pop.js"]'),
              css: !!document.querySelector('link[href*="pop.css"]'),
              api: typeof window.masyaPop === "object"
            })"""
        )
        assert loaded["script"] is True
        assert loaded["css"] is True
        page.wait_for_function("() => window.masyaPop && typeof window.masyaPop.isSoundOn === 'function'")
        assert page.evaluate("() => window.masyaPop.isSoundOn()") is True

        pressed = page.evaluate(
            """() => {
              const btn = document.querySelector('button.btn');
              const ev = new PointerEvent('pointerdown', {
                bubbles: true, cancelable: true, isPrimary: true,
                pointerType: 'mouse', pointerId: 1, button: 0,
                clientX: 40, clientY: 40
              });
              btn.dispatchEvent(ev);
              return {
                hasClass: btn.classList.contains('pop-press'),
                hasRipple: !!btn.querySelector('.pop-ripple'),
                defaultPrevented: ev.defaultPrevented
              };
            }"""
        )
        assert pressed["hasClass"] is True
        assert pressed["hasRipple"] is True
        assert pressed["defaultPrevented"] is False

        htmx_pressed = page.evaluate(
            """() => {
              const host = document.querySelector('main') || document.body;
              const btn = document.createElement('button');
              btn.type = 'button';
              btn.className = 'btn';
              btn.id = 'htmx-inserted-btn';
              btn.textContent = 'Дальше';
              host.appendChild(btn);
              if (window.htmx && typeof window.htmx.process === 'function') {
                window.htmx.process(btn);
              }
              document.body.dispatchEvent(new Event('htmx:afterSwap', { bubbles: true }));
              const ev = new PointerEvent('pointerdown', {
                bubbles: true, cancelable: true, isPrimary: true,
                pointerType: 'touch', pointerId: 2, button: 0,
                clientX: 50, clientY: 50
              });
              btn.dispatchEvent(ev);
              return btn.classList.contains('pop-press');
            }"""
        )
        assert htmx_pressed is True

        sound = page.evaluate(
            """() => {
              const t = document.createElement('button');
              t.type = 'button';
              t.id = 'sound-toggle';
              t.setAttribute('aria-label', 'Звук');
              t.setAttribute('aria-pressed', 'false');
              document.body.insertAdjacentElement('afterbegin', t);
              const off = window.masyaPop.isSoundOn();
              t.setAttribute('aria-pressed', 'true');
              const on = window.masyaPop.isSoundOn();
              t.remove();
              return { off, on };
            }"""
        )
        assert sound["off"] is False
        assert sound["on"] is True

        browser.close()

    assert errors == [], errors
