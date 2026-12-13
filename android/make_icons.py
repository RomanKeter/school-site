"""Иконки приложения из маскота Маси (static/img/mascot/zubrik-hello-face.svg) — PNG для всех плотностей."""
import base64
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
svg = (ROOT.parent / "static/img/mascot/zubrik-hello-face.svg").read_bytes()
src = "data:image/svg+xml;base64," + base64.b64encode(svg).decode()
SIZES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
html = f"""<html><body style="margin:0;background:transparent">
<div style="width:512px;height:512px;border-radius:112px;background:#F5F1EA;display:flex;align-items:center;justify-content:center;border:14px solid #4C6A85;box-sizing:border-box">
<img src="{src}" style="width:400px;height:400px;object-fit:contain"></div></body></html>"""
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for name, px in SIZES.items():
        p = b.new_page(viewport={"width": 512, "height": 512}, device_scale_factor=px / 512)
        p.set_content(html)
        p.wait_for_timeout(200)
        out = ROOT / f"app/src/main/res/mipmap-{name}/ic_launcher.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        p.screenshot(path=str(out), omit_background=True, clip={"x": 0, "y": 0, "width": 512, "height": 512})
        print(out, px)
    b.close()
