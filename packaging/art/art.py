"""Draws the README pictures from art.html into docs/."""
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
DOCS = HERE.parents[1] / "docs"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    page = b.new_page(viewport={"width": 1400, "height": 1200}, device_scale_factor=1.5)
    page.goto((HERE / "art.html").as_uri())
    for mode in ("light", "dark"):
        page.evaluate("m => document.documentElement.className = m", mode)
        for name in ("banner", "how"):
            page.locator("#" + name).screenshot(path=DOCS / f"{name}-{mode}.png", omit_background=True)
    for name in ("windows", "mac"):
        page.locator("#" + name).screenshot(path=DOCS / f"get-{name}.png", omit_background=True)
    b.close()
for mode in ("light", "dark"):
    png = DOCS / f"how-{mode}.png"
    Image.open(png).save(png.with_suffix(".webp"), quality=88)
    png.unlink()
