import heapq
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache

import numpy as np
import requests
from numba import njit
from scipy.spatial import cKDTree

from atlas import URL, check, direction, sizes
from cities import cities


def sample(p, n):
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    return np.column_stack([np.interp(np.linspace(0, d[-1], n), d, c) for c in p.T])


@njit(cache=True)
def route(xy, idx, end, cost, anchors, candidates, w):
    # Keep a beam of possible street nodes at each checkpoint. Every transition
    # is a graph traversal. Backtracking picks the cheapest complete chain.
    parent = np.empty(len(xy), np.int32)
    dist = np.full(len(xy), 1.0e20)
    touched = [0]
    beam = np.full(candidates.shape[1], 1.0e20)
    beam[0] = 0.0
    paths = [[0]]
    for level in range(1, len(anchors)):
        for k in touched:
            dist[k] = 1.0e20
        touched.clear()
        q = [(1.0e20, 0)]
        for j, a in enumerate(candidates[level - 1]):
            if beam[j] < dist[a]:
                dist[a] = beam[j]
                parent[a] = -1 - j
                touched.append(a)
                heapq.heappush(q, (beam[j], int(a)))
        ax, ay = anchors[level - 1]
        bx, by = anchors[level]
        dx = bx - ax
        dy = by - ay
        scale = 1.0 / max(1.0, dx * dx + dy * dy)
        target = candidates[level]
        count = 0
        cutoff = q[0][0] + w * 1.45
        while q:
            v, u = heapq.heappop(q)
            if v > cutoff or len(touched) > 7500:
                break
            if v > dist[u]:
                continue
            for a in target:
                if a == u:
                    count += 1
            if count == len(target):
                break
            for z in range(idx[u], idx[u + 1]):
                b = end[z]
                if dist[b] <= v:
                    continue
                x = (xy[u, 0] + xy[b, 0]) * 0.5 - ax
                y = (xy[u, 1] + xy[b, 1]) * 0.5 - ay
                t = min(1.0, max(0.0, (x * dx + y * dy) * scale))
                dev = ((x - t * dx) ** 2 + (y - t * dy) ** 2) ** 0.5
                alt = v + cost[z] * (1 + dev * 39 / w)
                if alt < dist[b]:
                    if dist[b] == 1.0e20:
                        touched.append(b)
                    dist[b] = alt
                    parent[b] = u
                    heapq.heappush(q, (alt, np.int64(b)))
        for j, e in enumerate(target):
            beam[j] = (
                dist[e] + 2.3 * ((xy[e, 0] - bx) ** 2 + (xy[e, 1] - by) ** 2) ** 0.5
            )
            seg = [int(e)]
            if dist[e] < 1.0e20:
                while parent[e] >= 0:
                    e = parent[e]
                    seg.append(int(e))
                seg.append(int(-parent[e] - 1))
            paths.append(seg)
        if beam.min() >= 1.0e20:
            return [0]
    best = np.argmin(beam)
    out = [int(candidates[-1, best])]
    for l in range(len(anchors) - 2, -1, -1):
        piece = paths[1 + l * len(beam) + best]
        out.extend(piece[1:-1])
        best = piece[-1]
    return out[::-1]


class Graph:
    def __init__(self, c):
        d = np.load("data/" + c + ".npz")
        self.xy = d["xy"]
        self.tree = cKDTree(self.xy)
        e = d["edges"]
        self.names = json.load(open("data/" + c + ".json"))
        a, b, k = np.r_[e, e[:, [1, 0, 2]]].T
        order = a.argsort()
        self.idx = np.r_[0, np.bincount(a, minlength=len(self.xy)).cumsum()]
        self.end = b[order]
        self.key = k[order]
        self.cost = np.maximum(
            0.1, np.linalg.norm(self.xy[a] - self.xy[b], axis=1)[order]
        )

    def solve(self, p, w):
        total = np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
        anchors = sample(p, int(np.clip(total / w * 17, 12, 105)))
        _, cand = self.tree.query(
            anchors, k=[1, 2, 3, 4, 5, 6, 8, 10, 13, 17, 23, 30, 40, 55, 75]
        )
        if np.linalg.norm(p[-1] - p[0]) < w * 0.038:
            cand[-1] = cand[0, 0]
        ids = route(self.xy, self.idx, self.end, self.cost, anchors, cand, float(w))
        if len(ids) < 6:
            return None
        line = self.xy[ids]
        seg = np.linalg.norm(np.diff(line, axis=0), axis=1)
        length = float(seg.sum())
        edges = np.sort(np.column_stack([ids[:-1], ids[1:]]), axis=1)
        unique = seg[np.unique(edges, axis=0, return_index=True)[1]].sum()
        a = sample(line, 160)
        b = sample(p, 160)
        err = np.r_[cKDTree(a).query(b)[0], cKDTree(b).query(a)[0]]
        loss = (
            (err.mean() + np.percentile(err, 95) * 0.45) / w
            + 0.09 * (1 - unique / max(1, length))
            + 0.03 * abs(length / total - 1)
        )
        return loss, ids, round(length), round(err.mean(), 1)

    def details(self, ids):
        names = []
        for i, j in zip(ids, ids[1:]):
            for n in range(self.idx[i], self.idx[i + 1]):
                if self.end[n] == j:
                    name = self.names[self.key[n]]
                    if name and name not in names:
                        names.append(name)
                    break
        return names


@lru_cache(6)
def graph(c):
    return Graph(c)


_pool = ThreadPoolExecutor(6, thread_name_prefix="qdrant")
_http = threading.local()
PREFETCH = int(os.getenv("RUNLINE_PREFETCH", "220"))
STEP = int(os.getenv("RUNLINE_STEP", "7"))


def one_query(pair):
    place, query = pair
    if not hasattr(_http, "client"):
        _http.client = requests.Session()
    start = time.perf_counter()
    response = check(_http.client.post(URL + "/points/query", json=query, timeout=15))
    return response["result"], dict(
        city=place,
        ms=round(response["time"] * 1000, 2),
        start=start,
        end=time.perf_counter(),
        candidates=len(response["result"]["points"]),
    )


def retrieve(sketch, city, width, target, emit=None):
    p = sample(sketch, 160)
    p = (p - (p.max(0) + p.min(0)) / 2) / np.ptp(p, axis=0).max() * 0.87
    # Estimate a physical map span from stroke arc length, allowing for detours.
    estimate = (
        target / (max(0.01, np.linalg.norm(np.diff(p, axis=0), axis=1).sum()) * 1.15)
        if target
        else None
    )
    if target:
        width = min(sizes, key=lambda z: abs(np.log(estimate / z)))
    probe = p * np.clip(estimate / width, 0.55, 1.09) if target else p
    ang = direction(np.gradient(probe, axis=0))
    grid = np.zeros((12, 12, 3), "f")
    x, y = ((probe + 0.5) * 12).astype(int).T
    np.add.at(grid, (y, x), np.column_stack([np.full(len(x), 0.85), ang]))
    roads = np.column_stack([probe, np.ones(len(p)), ang])[::STEP]
    must = []
    if city:
        must.append(dict(key="city", match=dict(value=city)))
    if width:
        must.append(dict(key="width", match=dict(value=width)))
    query = dict(
        prefetch=dict(
            query=grid.flatten().tolist(),
            using="grid",
            filter=dict(must=must),
            limit=PREFETCH,
            params={"exact": True},
        ),
        query=roads.tolist(),
        using="roads",
        limit=min(PREFETCH, 96 if target else 64),
        with_payload=True,
    )
    # A separate filtered shortlist for every city prevents a dense grid
    # in one city from filling the entire candidate budget.
    import copy

    queries = []
    for place in [city] if city else cities:
        part = copy.deepcopy(query)
        if not city:
            part["prefetch"]["filter"]["must"].append(
                dict(key="city", match=dict(value=place))
            )
        queries.append((place, part))
    start = time.perf_counter()
    pending = [_pool.submit(one_query, q) for q in queries]
    if emit:
        for job in as_completed(pending):
            _, row = job.result()
            emit("city", city=row["city"], ms=row["ms"])
    results = [job.result() for job in pending]
    elapsed = time.perf_counter() - start
    trace = []
    for _, event in results:
        event["start"] = round((event["start"] - start) * 1000, 2)
        event["end"] = round((event["end"] - start) * 1000, 2)
        trace.append(event)
    d = dict(
        time=elapsed, trace=trace, result=[v for v, _ in results], probes=len(roads)
    )
    return p, d, estimate


def match_distance(g, p, center, estimate, target):
    # Change the scale of the sketch, never the recorded street geometry.
    w = int(np.clip(estimate, 110, 12500))
    best = None
    for i in range(4):
        trial = g.solve(p * w + center, w)
        if not trial:
            if i:
                break
            w = int(np.clip(w * (1.36 if estimate < 400 else 0.92), 110, 12500))
            continue
        loss, ids, length, error = trial
        deviation = abs(length - target) / target
        score = loss + 0.49 * deviation + max(0.0, deviation - 0.045)
        if best is None or score < best[0]:
            best = (score, ids, length, error, w)
        if deviation < 0.009:
            break
        new = int(
            np.clip(
                w * np.clip((target / max(length, 1)) ** 0.82, 0.79, 1.22), 110, 12500
            )
        )
        if new == w:
            break
        w = new
    return best


def find(sketch, city="", width=0, verify=False, target=0, emit=None):
    start = time.perf_counter()
    p, d, estimate = retrieve(sketch, city, width, target, emit)
    if emit:
        emit("search", ms=round(d["time"] * 1000, 2))
    route_started = time.perf_counter()
    choices = []
    seen = []
    tested = 0
    winners = []
    for batch, row in zip(d["result"], d["trace"]):
        prior = len(choices)
        before = tested
        for rank, hit in enumerate(batch["points"]):
            m = hit["payload"]
            c = m["city"]
            w = m["width"]
            center = np.array([m["x"], m["y"]])
            if any(
                c == other and np.linalg.norm(center - q) < 0.42 * min(estimate or w, w)
                for other, q in seen
            ):
                continue
            seen.append((c, center))
            g = graph(c)
            if target:
                trial = match_distance(g, p, center, estimate, target)
                result = None
                if trial:
                    result = trial[:4]
                    w = trial[4]
            else:
                result = g.solve(p * w + center, w)
            tested += 1
            if result and (not target or abs(result[2] - target) <= 0.10 * target):
                loss, ids, length, error = result
                if verify:
                    assert all(
                        v in g.end[g.idx[u] : g.idx[u + 1]]
                        for u, v in zip(ids, ids[1:])
                    )
                line = g.xy[ids]
                names = g.details(ids)

                choices.append(
                    (
                        float(loss),
                        dict(
                            city=c,
                            center=center.tolist(),
                            width=w,
                            meters=length,
                            error=error,
                            streets=names[:10],
                            rank=rank + 1,
                            line=line.tolist(),
                        ),
                    )
                )
            if (tested - before >= 36 and (not target or len(choices) > prior)) or (
                not city
                and tested - before >= 16
                and len(choices) > prior
                and (
                    not target
                    or min(abs(v["meters"] - target) for _, v in choices[prior:])
                    <= 0.035 * target
                )
            ):
                break
        if len(choices) > prior:
            winners.append(min(choices[prior:], key=lambda r: r[0]))
        if emit:
            emit("planned", city=row["city"], checked=tested)
    connected = len(choices)
    if not city:
        choices = winners
    choices.sort(key=lambda r: r[0])
    return dict(
        options=[v for _, v in choices[: 5 if city else 6]],
        template=p.tolist(),
        checked=tested,
        connected=connected,
        target=target,
        ms=round(d["time"] * 1000, 2),
        queries=d["trace"],
        probes=d["probes"],
        prefetch=PREFETCH,
        routing_ms=round((time.perf_counter() - route_started) * 1000, 1),
        total=round((time.perf_counter() - start) * 1000),
    )


if __name__ == "__main__":
    t = np.linspace(0, np.pi * 2, 120)
    heart = np.c_[
        16 * np.sin(t) ** 3,
        -13 * np.cos(t) + 5 * np.cos(2 * t) + 2 * np.cos(3 * t) + np.cos(4 * t),
    ]
    for c in [*cities, ""]:
        r = find(heart, c)
        print(
            c,
            r["ms"],
            r["total"],
            [
                (v["city"], v["meters"], v["error"], len(v["line"]))
                for v in r["options"][:2]
            ],
            flush=True,
        )
