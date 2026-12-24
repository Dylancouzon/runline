import json

import numpy as np
import requests

from route import URL, check, cities, find, graph


def compare():
    rng = np.random.default_rng(551)
    points = {c: [] for c in cities}
    off = None
    while True:
        r = check(
            requests.post(
                URL + "/points/scroll",
                json=dict(limit=4000, offset=off, with_payload=True, with_vector=False),
            )
        )["result"]
        for q in r["points"]:
            m = q["payload"]
            points[m["city"]].append(m)
        off = r["next_page_offset"]
        if off is None:
            break
    t = np.linspace(0, 2 * np.pi, 140)
    sketches = {
        "heart": np.c_[
            16 * np.sin(t) ** 3,
            -13 * np.cos(t) + 5 * np.cos(2 * t) + 2 * np.cos(3 * t) + np.cos(4 * t),
        ],
        "star": np.array(
            [[np.sin(i * np.pi / 5), -np.cos(i * np.pi / 5)] for i in range(11)]
        )
        * np.where(np.arange(11) % 2, 0.46, 1)[:, None],
        "wave": np.c_[t, np.sin(t * 1.8)],
        "infinity": np.c_[np.cos(t), 0.53 * np.sin(t * 2)],
        "letter M": np.array([[0, 1], [0, 0], [0.55, 0.79], [1, 0], [1, 1]]),
        "triangle": np.array([[0, 1], [1, 1], [0.6, 0], [0, 1]]),
        "spiral": np.c_[t * np.cos(1.7 * t), t * np.sin(1.7 * t)],
        "bolt": np.array(
            [
                [54, 0],
                [15, 58],
                [46, 58],
                [33, 100],
                [87, 38],
                [54, 38],
                [70, 0],
                [54, 0],
            ]
        ),
    }
    rows = []
    for c in cities:
        g = graph(c)
        for name, sketch in sketches.items():
            for width in [0, 960, 1440, 2160]:
                r = find(sketch, c, width, verify=True)
                p = np.array(r["template"])
                # Both use the same geometric objective and graph search budget.
                choices = []
                pool = [m for m in points[c] if not width or m["width"] == width]
                for ix in rng.choice(len(pool), size=r["checked"], replace=False):
                    m = pool[ix]
                    w = m["width"]
                    q = p * w + [m["x"], m["y"]]
                    sol = g.solve(q, w)
                    if sol:
                        choices.append((float(sol[0]), sol[3] / w))
                a = r["options"]
                best = a[0] if a else None
                for v in a:
                    line = np.array(v["line"])
                    dist, ids = g.tree.query(line)
                    assert dist.max() < 0.01
                    assert (
                        abs(
                            np.linalg.norm(np.diff(line, axis=0), axis=1).sum()
                            - v["meters"]
                        )
                        < 0.55
                    )
                    if np.linalg.norm(p[0] - p[-1]) < 0.038:
                        assert np.allclose(line[0], line[-1])
                rows.append(
                    dict(
                        city=c,
                        shape=name,
                        width=width,
                        qConnected=r["connected"],
                        randomConnected=len(choices),
                        count=r["checked"],
                        qdrant=best["error"] / best["width"] if best else None,
                        random=min(choices)[1] if choices else None,
                        ms=r["ms"],
                        returned=len(a),
                    )
                )
        print(c, len(rows), flush=True)
    json.dump(rows, open("evaluation.json", "w"), indent=2)
    a = np.array(
        [[r["qdrant"], r["random"]] for r in rows if r["random"] and r["qdrant"]]
    )
    print(
        len(a),
        np.median(a, axis=0),
        np.sum(a[:, 0] < a[:, 1]),
        sum(x["returned"] for x in rows),
        np.median([r["ms"] for r in rows]),
    )


if __name__ == "__main__":
    compare()
