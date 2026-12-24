"""Pre-render 3 km street tiles from the same local OSM geometry as the router."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from cities import cities


def build(c):
    root = Path("web/maps") / c
    root.mkdir(exist_ok=True, parents=True)
    f = np.load("data/" + c + ".npz")
    m = np.load("data/" + c + "-blocks.npz")
    im = Image.new("P", (10500, 10500))
    im.putpalette(bytes.fromhex("162025 263238 0b3449 1f3933 303f43 485559"))
    pen = ImageDraw.Draw(im)
    idx, t = m["idx"], m["t"]
    a = np.rint(m["xy"] * 0.5 + 5250).astype("i")
    for k in [3, 1, 2]:
        for i in np.flatnonzero(t == k):
            pen.polygon(a[idx[i] : idx[i + 1]].flatten().tolist(), fill=k)
    xy = np.rint(f["xy"] * 0.5 + 5250).astype("i")
    e = f["edges"]
    for k in [False, True]:
        for v in xy[e[(e[:, 2] != 0) == k, :2]].reshape(-1, 4).tolist():
            pen.line(v, fill=5 if k else 4, width=2 if k else 1)
    for j in range(7):
        for i in range(7):
            tile = im.crop((1500 * i, 1500 * j, 1500 * (i + 1), 1500 * (j + 1)))
            tile.save(root / f"{i}-{j}.png", bits=4, compress_level=4)
    print(c, flush=True)


if __name__ == "__main__":
    for city in cities:
        build(city)
