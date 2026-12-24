import logging
import threading
from queue import SimpleQueue
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import orjson
import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from atlas import URL, check
from cities import cities
from route import find, graph

app = FastAPI()
app.add_middleware(GZipMiddleware, minimum_size=1500, compresslevel=3)


class Drawing(BaseModel):
    points: list[tuple[float, float]] = Field(min_length=2, max_length=2500)
    city: str = ""
    target: int = 0


@app.get("/stats")
def stats():
    return dict(
        cities=cities,
        tiles=check(requests.get(URL, timeout=4))["result"]["points_count"],
    )


workers = ThreadPoolExecutor(3, thread_name_prefix="draw")
capacity = threading.BoundedSemaphore(3)


def stream_draw(a, q):
    events = SimpleQueue()

    def emit(kind, **values):
        events.put(
            b"data: "
            + orjson.dumps(dict(kind=kind, **values), option=orjson.OPT_SERIALIZE_NUMPY)
            + b"\n\n"
        )

    def run():
        try:
            emit("start", cities=[q.city] if q.city else list(cities))
            result = find(a, q.city, target=q.target, emit=emit)
            emit("done", result=result)
        except Exception:
            logging.exception("Drawing failed")
            emit("error")
        finally:
            capacity.release()
            events.put(None)

    workers.submit(run)
    return StreamingResponse(
        iter(events.get, None),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@app.post("/draw")
def draw(q: Drawing, request: Request):
    a = np.array(q.points)
    if (
        q.city
        and q.city not in cities
        or q.target != 0
        and not 1000 <= q.target <= 10000
        or not np.isfinite(a).all()
        or np.abs(a).max() > 1e6
        or np.ptp(a, axis=0).max() < 1e-5
    ):
        raise HTTPException(422)
    if not capacity.acquire(blocking=False):
        raise HTTPException(429, headers={"Retry-After": "1"})
    if "text/event-stream" in request.headers.get("accept", ""):
        return stream_draw(a, q)
    try:
        return find(a, q.city, target=q.target)
    except requests.RequestException:
        raise HTTPException(503)
    finally:
        capacity.release()


@lru_cache(3)
def blocks(city):
    f = Path("data/" + city + "-blocks.npz")
    if f.exists():
        return dict(np.load(f))


@app.get("/scene/{city}/{x}/{y}/{w}")
def scene(city: str, x: int, y: int, w: int):
    return Response(background(city, x, y, w), media_type="application/json")


@lru_cache(15)
def background(city, x, y, w):
    if city not in cities or not 110 <= w <= 12500 or max(abs(x), abs(y)) > 9500:
        raise HTTPException(404)
    g = graph(city)
    center = np.array([x, y])
    rad = w * (1.17 if w <= 2600 else 0.86)
    ids = g.tree.query_ball_point(center, rad * 1.41)
    out = [[], [], [], [], [], []]
    names = {}
    used = []
    if w > 3600:
        # Vectorized rendering for long, almost straight runs.
        a = np.asarray(ids)
        mask = np.zeros(len(g.xy), bool)
        mask[a] = True
        ii = np.repeat(np.arange(len(g.xy)), np.diff(g.idx))
        use = (ii < g.end) & mask[ii] & (g.key > 0)
        paths = np.column_stack([g.xy[ii[use]], g.xy[g.end[use]]]).astype("i")
        out[1] = paths.ravel().tolist()
        return orjson.dumps(out)
    for i in ids:
        a = g.xy[i]
        if abs(a[0] - x) > rad or abs(a[1] - y) > rad:
            continue
        for z in range(g.idx[i], g.idx[i + 1]):
            j = g.end[z]
            if j < i:
                continue
            b = g.xy[j]
            name = g.names[g.key[z]]
            out[1 if name else 0].extend((int(a[0]), int(a[1]), int(b[0]), int(b[1])))
            if name and len(name) <= 27:
                d = float((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2)
                if d > names.get(name, (0,))[0]:
                    names[name] = (
                        d,
                        ((a + b) / 2).tolist(),
                        float(np.arctan2(b[1] - a[1], b[0] - a[0])),
                    )
    for name, (d, pos, angle) in sorted(names.items(), key=lambda r: -r[1][0]):
        if d < 100:
            break
        if any(
            (px - pos[0]) ** 2 + (py - pos[1]) ** 2 < (w * 0.155) ** 2
            for px, py in used
        ):
            continue
        used.append(pos)
        out[5].append([name, *pos, angle])
        if len(used) >= 140:
            break
    m = blocks(city)
    if m:
        idx = m["idx"]
        for i in np.where(
            (m["lo"][:, 0] < x + rad)
            & (m["hi"][:, 0] > x - rad)
            & (m["lo"][:, 1] < y + rad)
            & (m["hi"][:, 1] > y - rad)
        )[0]:
            out[int(m["t"][i]) + 1].append(
                m["xy"][idx[i] : idx[i + 1]].flatten().tolist()
            )
    return orjson.dumps(out)


app.mount("/", StaticFiles(directory="web", html=True))
