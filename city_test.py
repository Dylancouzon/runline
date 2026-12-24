import os
import statistics
from pathlib import Path

from playwright.sync_api import sync_playwright

out = Path(os.getenv("SHOTS", ".runline/screens"))
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    for w in [1440, 390]:
        tab = b.new_page(viewport={"width": w, "height": 900})
        errors = []
        tab.on("pageerror", lambda e: errors.append(str(e)))
        tab.on(
            "response",
            lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None,
        )
        tab.goto(os.getenv("RUNLINE_URL", "http://127.0.0.1:8812/"))
        tab.wait_for_selector("#replay:enabled")
        print(
            w,
            tab.evaluate('[result.ms,$("network").textContent,preview.length,!!scene]'),
            flush=True,
        )
        assert tab.locator("#loader").is_hidden()
        assert tab.evaluate(
            'document.getElementById("htime").textContent===duration(result.http)'
        )
        times = tab.evaluate("result.queries.map(q=>q.ms)")
        assert tab.inner_text("#qtime") == tab.evaluate(
            "ms=>duration(ms)", statistics.median(times)
        )
        assert tab.inner_text("#qlabel") == "Qdrant median"
        tab.evaluate("""() => {
            showTrace({...result, ms:35000,queries:result.queries.map((q,i)=>({...q,ms:[9,20,10,12,60,18][i]}))})
        }""")
        assert tab.inner_text("#qtime") == "15 ms"
        assert "Batch elapsed 35.00 s" in tab.text_content("#entries")
        tab.evaluate("showTrace(result)")
        tab.click("#summary")
        assert tab.locator("#entries > div").count() == 6
        tab.wait_for_timeout(1800)
        tab.screenshot(path=out / f"log{w}.jpg", full_page=True, quality=92)
        tab.click("#minus")
        tab.wait_for_selector("#overview .leaflet-tile-loaded", timeout=7500)
        tab.wait_for_timeout(1300)
        tab.screenshot(path=out / f"overview{w}.jpg", full_page=True, quality=92)
        print(
            tab.evaluate(
                "[worldMap.getZoom(),worldMap.getBounds().contains(routeLayer.getLayers()[0].getBounds()),document.documentElement.scrollWidth]"
            ),
            errors[:3],
            flush=True,
        )
        tab.click("#cityview")
        assert tab.locator("#overview").is_hidden()
        tab.click("#cityview")
        tab.click("#plus")
        tab.click("#home")
        assert tab.locator("#overview").is_hidden()
        assert not errors, errors[:3]
    b.close()
