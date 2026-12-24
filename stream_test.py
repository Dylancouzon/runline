"""Check the live stream and the legacy JSON response against a running app."""

import json
import os
import time
import requests

url = os.getenv("RUNLINE_URL", "http://127.0.0.1:8821").rstrip("/") + "/draw"
payload = dict(points=[[0, 0], [1, 1], [0, 1], [0, 0]], target=5000)
start = time.perf_counter()
events = []
with requests.post(
    url, json=payload, headers={"Accept": "text/event-stream"}, stream=True, timeout=45
) as response:
    response.raise_for_status()
    assert response.headers["Content-Type"].startswith("text/event-stream")
    for row in response.iter_lines(chunk_size=None):
        if not row:
            continue
        item = json.loads(row.removeprefix(b"data: "))
        events.append(item)
        print(
            round((time.perf_counter() - start) * 1000),
            item["kind"],
            item.get("city", ""),
            item.get("ms", ""),
            flush=True,
        )
assert [a["kind"] for a in events] == ["start"] + ["city"] * 6 + ["search"] + [
    "planned"
] * 6 + ["done"]
data = events[-1]["result"]
assert events[7]["ms"] == data["ms"]
assert {e["city"]: e["ms"] for e in events[1:7]} == {
    r["city"]: r["ms"] for r in data["queries"]
}
assert [e["city"] for e in events[8:14]] == events[0]["cities"]
assert events[-2]["checked"] == data["checked"]
payload["city"] = "Berlin"
r = requests.post(url, json=payload, timeout=30)
r.raise_for_status()
assert [a["city"] for a in r.json()["queries"]] == ["Berlin"]
