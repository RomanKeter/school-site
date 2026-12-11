"""«Все уроки без интернета» (D-710): библиотека тем, страница-оболочка и совпадение JS-проверки с сервером."""
import json
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from apps.content.models import Exercise
from apps.learning.checkers import check
from apps.learning.models import Attempt
from apps.learning.offline import build_library
from tests.test_integration import login_child

ROOT = Path(__file__).resolve().parent.parent


def test_library_requires_child(client, family, content):
    assert client.get("/offline/library/").status_code == 302
    assert client.get("/offline/library/data/").status_code == 302


def test_library_page_and_data(client, family, content):
    _, child = family
    login_child(client, child)
    page = client.get("/offline/library/")
    assert page.status_code == 200
    html = page.content.decode()
    assert "Скачать все уроки" in html and "offline-library.js" in html
    r = client.get("/offline/library/data/")
    assert r.status_code == 200
    lib = r.json()
    total = Exercise.objects.filter(status="published", is_template=False).exclude(type="flashcard").count()
    assert lib["counts"]["exercises"] == total > 0
    in_tree = sum(len(sk["exercises"]) for s in lib["subjects"] for u in s["units"] for t in u["topics"] for sk in t["skills"])
    assert in_tree == total
    ex = next(sk["exercises"][0] for s in lib["subjects"] for u in s["units"] for t in u["topics"] for sk in t["skills"] if sk["exercises"])
    assert {"id", "type", "payload", "answer"} <= set(ex)
    assert "/offline/library/" in lib["assets"] and "/static/js/offline-library.js" in lib["assets"]
    assert client.get("/offline/library/version/").json()["version"] == lib["version"]


def test_home_has_offline_tile(client, family, content):
    _, child = family
    login_child(client, child)
    assert "Все уроки без интернета" in client.get("/home/").content.decode()


def test_library_answers_sync_as_free_practice(client, family, content):
    _, child = family
    login_child(client, child)
    lib = build_library(child)
    ex = next(sk["exercises"][0] for s in lib["subjects"] for u in s["units"] for t in u["topics"] for sk in t["skills"] if sk["exercises"])
    item = {"client_uuid": str(uuid.uuid4()), "client_created_at": "2026-12-03T10:00:00-08:00",
            "exercise_id": ex["id"], "answer": {"id": "zzz", "value": "-999999"}, "attempt_no": 1,
            "client_correct": False, "client_final": False, "context": "free"}
    r = client.post("/offline/sync/", data=json.dumps({"items": [item, item]}), content_type="application/json")
    assert r.status_code == 200 and r.json()["ok"]
    assert Attempt.objects.filter(child=child, exercise_id=ex["id"], context="free", offline=True).count() == 1


def _variants(e):
    a, t = e.answer or {}, e.type
    if t in ("single_choice", "fill_blank_choice", "audio_text_choice", "fill_letters"):
        opts = [o["id"] for o in (e.payload or {}).get("options", [])]
        return [{"id": o} for o in opts]
    if t in ("number_input", "equation"):
        v = str(a.get("value"))
        return [{"value": v}, {"value": v.replace(".", ",")}, {"value": " " + v + " "}, {"value": v + "1"}, {"value": ""}]
    if t == "fraction_input":
        v = str(a.get("value"))
        n, _, d = v.partition("/")
        alt = f"{int(n) * 2}/{int(d) * 2}" if n.lstrip("-").isdigit() and d.isdigit() else v
        return [{"value": v}, {"value": alt}, {"value": "1/1"}, {"value": "abc"}]
    if t in ("text_input", "dictation", "letter_tiles"):
        v = str(a.get("value") or (a.get("accept") or [""])[0])
        return [{"value": v}, {"value": v.upper()}, {"value": v.replace("е", "ё")}, {"value": v + "x"}, {"value": v.rstrip(".!?")}]
    if t == "matching":
        pairs = a.get("pairs") or {}
        keys = list(pairs)
        swapped = dict(pairs)
        if len(keys) > 1:
            swapped[keys[0]], swapped[keys[1]] = pairs[keys[1]], pairs[keys[0]]
        return [{"pairs": pairs}, {"pairs": swapped}]
    if t == "drag_order":
        o = a.get("order") or []
        return [{"order": o}, {"order": list(reversed(o))}]
    if t == "categorize":
        b = a.get("buckets") or {}
        return [{"buckets": b}, {"buckets": {k: [] for k in b}}]
    if t == "step_by_step":
        st = [str(s.get("answer")) for s in (a.get("steps") or [])]
        return [{"steps": st}, {"steps": st[:-1] + ["0"]}]
    if t == "punctuation":
        c = a.get("commas") or []
        return [{"commas": c}, {"commas": c + [0]}, {"commas": []}]
    if t == "morphemes":
        lb = a.get("labels") or ""
        return [{"labels": lb, "zero": a.get("zero")}, {"labels": lb, "zero": not a.get("zero")}, {"labels": "k" * len(lb), "zero": False}]
    return []


@pytest.mark.skipif(shutil.which("node") is None, reason="нужен node")
def test_js_checker_matches_server(db, tmp_path):
    """Каждое задание из content_samples: JS-проверка офлайн-библиотеки = серверный чекер."""
    from django.core.management import call_command

    call_command("import_all_content")
    cases = []
    for e in Exercise.objects.exclude(type="flashcard"):
        for g in _variants(e):
            cases.append({"type": e.type, "payload": e.payload, "answer": e.answer, "given": g,
                          "server": check(e.type, e.payload or {}, e.answer or {}, g).correct, "id": e.id})
    assert len(cases) > 2000
    data = tmp_path / "cases.json"
    data.write_text(json.dumps(cases, ensure_ascii=False))
    script = tmp_path / "run.js"
    script.write_text(
        "global.window=global;global.document={readyState:'complete',getElementById:()=>null};"
        "global.location={hash:''};global.addEventListener=()=>{};"
        f"require({json.dumps(str(ROOT / 'static/js/offline-library.js'))});"
        f"const cs=JSON.parse(require('fs').readFileSync({json.dumps(str(data))}));"
        "const bad=cs.filter(c=>window.MasyaLibrary.check(c.type,c.payload,c.answer,c.given).correct!==c.server)"
        ".map(c=>({id:c.id,type:c.type,given:c.given,server:c.server}));"
        "console.log(JSON.stringify({n:cs.length,bad:bad.slice(0,10),nbad:bad.length}));"
    )
    out = json.loads(subprocess.run(["node", str(script)], capture_output=True, text=True, check=True).stdout)
    assert out["nbad"] == 0, out["bad"]
