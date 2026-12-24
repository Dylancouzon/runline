import os

import numpy as np
import orjson
import requests
from scipy.ndimage import gaussian_filter

from cities import cities

URL = "http://127.0.0.1:6394/collections/runline_osm2"
sizes = [960, 1440, 2160]


def check(r):
    if not r.ok:
        raise ValueError(r.text[:350])
    return r.json()


def direction(d):
    x, y = d.T
    return np.stack([x * x - y * y, 2 * x * y], 1) / np.maximum(
        (x * x + y * y)[:, None], 1e-9
    )


def atlas(city):
    data = np.load("data/" + city + ".npz")
    edge = data["edges"]
    xy = data["xy"]
    a, b = xy[edge[:, :2]].transpose(1, 0, 2)
    d = b - a
    n = np.maximum(1, np.ceil(np.linalg.norm(d, axis=1) / 18).astype("i"))
    t = (np.arange(n.sum()) + 0.5 - np.repeat(n.cumsum() - n, n)) / np.repeat(n, n)
    pos = np.repeat(a, n, axis=0) + t[:, None] * np.repeat(d, n, axis=0)
    ang = np.repeat(direction(d), n, axis=0)
    for level, w in enumerate(sizes):
        fields = []
        for g in [12, 32]:
            cell = w // g
            radius = int(11000 / cell) + 2
            ix, iy = (np.floor(pos / cell).astype("i") + radius).T
            f = np.zeros((2 * radius, 2 * radius, 5), "f")
            np.add.at(f, (iy, ix), np.column_stack([np.ones(len(pos)), ang, pos]))
            if g == 12:
                f = gaussian_filter(f, (0.49, 0.49, 0))
            den = f[:, :, 0].copy()
            f[:, :, 1:] /= np.maximum(0.0001, den[:, :, None])
            f[:, :, 0] = np.tanh(den / (cell / 22))
            f[:, :, 1:3] *= f[:, :, 0:1]
            fields.append(f)
        batch = []
        stride = w // 6
        for y in range(-54, 55):
            if abs(y * stride) > 9300:
                continue
            for x in range(-54, 55):
                if abs(x * stride) > 9300:
                    continue
                tiles = []
                for f, g in zip(fields, [12, 32]):
                    i, j = (
                        np.rint(np.array([y, x]) * g / 6).astype(int)
                        + len(f) // 2
                        - g // 2
                    )
                    tiles.append(f[i : i + g, j : j + g])
                v = tiles[0][:, :, :3]
                if v[:, :, 0].mean() < 0.21:
                    continue
                m = tiles[1]
                m = m[m[:, :, 0] > 0.1]
                if len(m) < 20:
                    continue
                p = (m[:, 3:] - [x * stride, y * stride]) / w
                streets = np.column_stack(
                    [2 * p, -(p * p).sum(1), m[:, 1:3] * 0.00040]
                ).astype("f")
                id = (
                    list(cities).index(city) * 100000
                    + level * 20000
                    + (y + 54) * 110
                    + x
                    + 54
                )
                batch.append(
                    dict(
                        id=id,
                        vector=dict(grid=v.flatten(), roads=streets),
                        payload=dict(city=city, width=w, x=x * stride, y=y * stride),
                    )
                )
                if len(batch) >= 128:
                    send(batch)
                    batch = []
        if batch:
            send(batch)
        print(city, w, flush=True)


def send(batch):
    check(
        requests.put(
            URL + "/points?wait=true",
            data=orjson.dumps({"points": batch}, option=orjson.OPT_SERIALIZE_NUMPY),
            headers={"Content-Type": "application/json"},
            timeout=60,
        )
    )


if __name__ == "__main__":
    import sys

    if requests.get(URL).status_code == 404:
        cfg = dict(
            distance="Dot",
            datatype=os.getenv("RUNLINE_DTYPE", "float16"),
            hnsw_config={"m": 0},
        )
        check(
            requests.put(
                URL,
                json={
                    "vectors": {
                        "grid": dict(cfg, size=432),
                        "roads": dict(
                            cfg, size=5, multivector_config={"comparator": "max_sim"}
                        ),
                    },
                    "optimizers_config": {
                        "indexing_threshold": 0,
                        "default_segment_number": 6,
                    },
                },
            )
        )
        for f, t in [("city", "keyword"), ("width", "integer")]:
            check(
                requests.put(
                    URL + "/index?wait=true", json=dict(field_name=f, field_schema=t)
                )
            )
    for c in sys.argv[1:] or cities:
        atlas(c)
