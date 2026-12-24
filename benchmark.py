"""Measure fresh Qdrant calls from a running Runline instance."""

import argparse
import json
import time
import requests
from statistics import median


def run(url, rounds):
    client = requests.Session()
    traces = []
    shapes = [
        [(0, 1), (0, 0), (0.5, 0.55), (1, 0), (1, 1)],
        [(0, 0), (1, 1), (0, 1), (1, 0)],
        [(0, 1), (0.5, 0), (1, 1), (0, 1)],
    ]
    for i in range(rounds):
        start = time.perf_counter()
        r = client.post(
            url.rstrip("/") + "/draw",
            json=dict(points=shapes[i % 3], target=5000 if i % 2 else 0),
            timeout=45,
        )
        r.raise_for_status()
        d = r.json()
        assert len(d["queries"]) == 6
        traces.append(
            dict(
                wall=round((time.perf_counter() - start) * 1000, 1),
                elapsed=d["ms"],
                routing=d["routing_ms"],
                queries=d["queries"],
            )
        )
        print(
            i,
            traces[-1]["elapsed"],
            traces[-1]["routing"],
            [x["ms"] for x in d["queries"]],
            flush=True,
        )
    print(
        "Median Qdrant city / parallel elapsed / route / HTTP in ms",
        median(q["ms"] for r in traces for q in r["queries"]),
        *[median(r[k] for r in traces) for k in ("elapsed", "routing", "wall")],
    )
    return traces


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8812")
    p.add_argument("--rounds", type=int, default=6)
    p.add_argument("--save")
    a = p.parse_args()
    traces = run(a.url, a.rounds)
    if a.save:
        from pathlib import Path

        Path(a.save).write_text(json.dumps(traces, indent=2))
