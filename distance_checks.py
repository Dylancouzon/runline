import json
from pathlib import Path

import numpy as np

# Use the actual preset coordinates from the browser.
from playwright.sync_api import sync_playwright

from route import find

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    tab = b.new_page()
    tab.goto("http://127.0.0.1:8812/")
    shapes = tab.evaluate("shapes")
    b.close()
rows = []
for name in shapes:
    for km in [1, 3, 5, 10]:
        r = find(np.array(shapes[name]), target=km * 1000, verify=True)
        cities = {m["city"]: m["meters"] for m in r["options"]}
        print(name, km, len(cities), list(cities.values()), flush=True)
        assert len(cities) == len(r["options"]) and all(
            abs(v - km * 1000) <= 100 * km for v in cities.values()
        )
        rows.append(dict(shape=name, km=km, meters=cities))
Path("distances.json").write_text(json.dumps(rows, indent=2))
