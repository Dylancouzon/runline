import os
import xml.etree.ElementTree as ET
from pathlib import Path

from playwright.sync_api import sync_playwright

out = Path(os.getenv("SHOTS", ".runline/screens"))
out.mkdir(parents=True, exist_ok=True)


def test(p, w, h):
    b = p.chromium.launch(channel="chrome")
    page = b.new_page(viewport={"width": w, "height": h})
    page.set_default_timeout(30000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.status) if r.status >= 400 else None)
    page.goto(os.getenv("RUNLINE_URL", "http://127.0.0.1:8812/"))

    def ready():
        page.wait_for_selector("#poster:enabled")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert page.evaluate("item.line.length>4 && scene[0].length>0")

    ready()
    assert page.evaluate(
        "new Set(result.options.map(m=>m.city)).size===6 && result.options.length===6"
    )
    assert page.evaluate(
        "Object.keys(shapes).length===6 && !shapes.Qdrant && item.line[0].join()===item.line.at(-1).join()"
    )
    page.wait_for_timeout(2100)
    assert page.evaluate("ink.firstChild.points[60].y>ink.firstChild.points[0].y")
    page.screenshot(path=out / f"screen{w}.jpg", full_page=True, quality=95)
    if w == 1440:
        with page.expect_download() as d:
            page.click("#poster")
        d.value.save_as(out / "poster.png")
    for name in ["Bolt", "Star", "Ghost", "Infinity", "Mountain"]:
        page.click("[title=" + name + "]")
        ready()
    page.select_option("#city", "Berlin")
    ready()
    page.select_option("#distance", "5000")
    ready()
    page.click("#clear")
    box = page.locator("#ink").bounding_box()

    def move(x, y):
        page.mouse.move(
            box["x"] + x * box["width"], box["y"] + y * box["height"], steps=10
        )

    move(0.14, 0.85)
    page.mouse.down()
    for xy in [(0.23, 0.15), (0.5, 0.6), (0.74, 0.17), (0.86, 0.82)]:
        move(*xy)
    page.mouse.up()
    ready()
    assert page.evaluate(
        'item.city=="Berlin" && result.target==5000 && Math.abs(item.meters-5000)<350 && result.template.length===160'
    )
    page.click("#overlay")
    page.click("#plus")
    page.click("#home")
    page.locator("#list button").nth(1).click()
    ready()
    with page.expect_download() as d:
        page.click("#save")
    root = ET.parse(d.value.path())
    assert len(root.findall(".//{*}trkpt")) == page.evaluate("item.line.length")
    page.click("#explain")
    page.click("#close")
    if w == 1440:
        page.wait_for_timeout(1600)
        page.screenshot(path=out / "freehand.jpg", quality=95)
    assert not errors, errors
    print(w, "passed", flush=True)
    b.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        for w, h in [(1440, 900), (390, 844), (320, 710)]:
            test(p, w, h)
