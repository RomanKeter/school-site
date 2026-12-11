"""E2E (вручную): «Все уроки без интернета» на телефоне — скачать, выключить сеть, решать задания.

Запуск: локальный сервер на BASE (по умолчанию http://127.0.0.1:8765), ребёнок CHILD_ID с PIN.
    python tests/e2e_offline_library.py
"""
import json
import os
import sys
import time

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://127.0.0.1:8765")
CHILD_ID = os.environ.get("CHILD_ID", "2")
PIN = os.environ.get("CHILD_PIN", "4321")
SHOTS = os.environ.get("SHOTS", "/tmp/offline-shots")
os.makedirs(SHOTS, exist_ok=True)
log = []


def step(msg):
    log.append(msg)
    print("✓", msg, flush=True)


def wait_js(page, js, timeout=15000):
    """Ожидание условия без eval на странице (на сайте CSP script-src 'self')."""
    end = time.time() + timeout / 1000
    while time.time() < end:
        if page.evaluate(js):
            return
        time.sleep(0.2)
    raise TimeoutError(js)


def answer_current(page, correct=True):
    info = page.evaluate("""() => {
      const id = Number(document.querySelector('.lib-task').dataset.exId);
      const st = window.MasyaLibrary.state;
      for (const k in st.skills) { const ex = st.skills[k].skill.exercises.find(e => e.id === id); if (ex) return ex; }
      return null; }""")
    t, a, p = info["type"], info["answer"], info["payload"]
    if t in ("single_choice", "fill_blank_choice", "audio_text_choice", "fill_letters"):
        cid = a["correct"][0]
        if not correct:
            cid = next(o["id"] for o in p["options"] if o["id"] not in a["correct"])
        page.click(f'[data-choice="{cid}"]')
    elif t in ("number_input", "equation", "text_input", "dictation"):
        v = str(a.get("value") or a.get("accept", [""])[0])
        page.fill('[name="value"]', v if correct else v + "9")
        page.click("[data-check]")
    else:
        raise RuntimeError("неожиданный тип " + t)
    return t


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                              locale="ru-RU")
    page = ctx.new_page()
    page.goto(f"{BASE}/start/{CHILD_ID}/")
    for d in PIN:
        page.click(f'[data-digit="{d}"]')
    page.wait_for_url("**/home/**", timeout=15000)
    step("ребёнок вошёл по PIN, открыта /home/")
    page.click("[data-offline-tile]")
    page.wait_for_url("**/offline/library/**")
    page.evaluate("navigator.serviceWorker.ready")
    page.reload()
    wait_js(page, "navigator.serviceWorker.controller !== null", timeout=15000)
    step("service worker управляет страницей")
    page.screenshot(path=f"{SHOTS}/01-before-download.png")
    page.click("[data-lib-download]")
    wait_js(page, "document.getElementById('lib-status').textContent.includes('Готово')", timeout=60000)
    status = page.inner_text("#lib-status")
    step("скачано: " + status)
    page.screenshot(path=f"{SHOTS}/02-downloaded.png", full_page=True)
    time.sleep(1)

    ctx.set_offline(True)
    page.goto(f"{BASE}/offline/library/")
    assert page.evaluate("navigator.onLine") is False
    page.wait_for_selector(".lib-subj")
    subjects = page.eval_on_selector_all(".lib-subj", "els => els.map(e => e.innerText.replace(/\\s+/g,' '))")
    step(f"СЕТЬ ВЫКЛЮЧЕНА, страница открылась из кэша; предметов: {len(subjects)} — {subjects}")
    page.screenshot(path=f"{SHOTS}/03-offline-subjects.png", full_page=True)
    # навигация по другой странице сайта без сети ведёт в библиотеку или кэш
    page.click('a[href="#/s/math"]')
    page.wait_for_selector(".lib-skill")
    page.screenshot(path=f"{SHOTS}/04-offline-math.png")
    page.click(".lib-skill >> nth=0")
    page.wait_for_selector(".lib-theory")
    theory = page.inner_text(".lib-theory")[:120].replace("\n", " ")
    step("тема открыта без сети, теория: " + theory)
    page.screenshot(path=f"{SHOTS}/05-offline-theory.png", full_page=True)
    page.click("[data-start]")
    page.wait_for_selector(".lib-task")
    prog1 = page.inner_text("[data-progress]")
    t = answer_current(page, correct=True)
    page.wait_for_selector(".lib-ok")
    step(f"{prog1}: верный ответ ({t}) → «{page.inner_text('.lib-ok')}»")
    page.screenshot(path=f"{SHOTS}/06-offline-correct.png")
    wait_js(page, "document.querySelector('[data-progress]') && document.querySelector('[data-progress]').textContent !== %s" % json.dumps(prog1), timeout=5000)
    prog2 = page.inner_text("[data-progress]")
    step(f"автоматический переход к следующему: «{prog2}»")
    t = answer_current(page, correct=False)
    page.wait_for_selector(".lib-bad")
    btns = page.eval_on_selector_all(".lib-wrong-actions .btn", "els=>els.map(e=>e.innerText.trim())")
    assert "Ещё раз" not in " ".join(btns)
    assert page.query_selector(".lib-ok") is None or not page.is_visible(".lib-ok")
    step(f"неверный ответ ({t}) → «{page.inner_text('.lib-bad')}», кнопки: " + ", ".join(btns))
    page.click("[data-why]")
    page.wait_for_selector(".lib-why:not([hidden])")
    step("«Почему так?» → " + page.inner_text(".lib-why")[:160].replace("\n", " "))
    page.screenshot(path=f"{SHOTS}/07-offline-why.png", full_page=True)
    page.click("[data-next]")
    wait_js(page, "document.querySelector('[data-progress]').textContent !== %s" % json.dumps(prog2))
    step("«Дальше →» → " + page.inner_text("[data-progress]"))
    queued = page.evaluate("""() => new Promise(r => { const q = indexedDB.open('masya-offline'); q.onsuccess = () => {
        const c = q.result.transaction('queue').objectStore('queue').count(); c.onsuccess = () => r(c.result); }; })""")
    step(f"в очереди без сети: {queued} ответа(ов); надпись: «{page.inner_text('#lib-queue')}»")
    assert queued >= 2

    ctx.set_offline(False)
    page.evaluate("window.dispatchEvent(new Event('online'))")
    wait_js(page, """() => new Promise(r => { const q = indexedDB.open('masya-offline'); q.onsuccess = () => {
        const c = q.result.transaction('queue').objectStore('queue').count(); c.onsuccess = () => r(c.result === 0); }; })""", timeout=15000)
    step("сеть включена → очередь отправлена на /offline/sync/ и очищена")
    browser.close()
print(json.dumps(log, ensure_ascii=False))
