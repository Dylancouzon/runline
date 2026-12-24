import json
import sys

import numpy as np
import osmium as o
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

from cities import cities


def build(city):
    lat, lon = cities[city]
    scale = np.cos(np.radians(lat)) * 111320
    edges = []
    points = {}
    names = {"": 0}
    proc = (
        o.FileProcessor(".runline/extracts/" + city + ".osm.pbf")
        .with_locations()
        .with_filter(o.filter.KeyFilter("highway"))
    )
    for w in proc:
        if not w.is_way():
            continue
        t = w.tags
        h = t.get("highway")
        if h not in (
            "living_street",
            "residential",
            "footway",
            "pedestrian",
            "unclassified",
            "tertiary",
            "secondary",
            "primary",
            "path",
            "steps",
            "cycleway",
            "service",
            "track",
        ):
            continue
        if (
            t.get("foot", t.get("access"))
            in (
                "no",
                "private",
                "customers",
                "permit",
                "destination",
                "delivery",
                "use_sidepath",
            )
            or t.get("area") == "yes"
            or t.get("service") in ("driveway", "parking_aisle", "drive-through")
            or t.get("sidewalk") == "no"
            or t.get("indoor") == "yes"
        ):
            continue
        if (
            h in ("primary", "secondary", "cycleway")
            and t.get("foot") not in ("yes", "designated", "permissive")
            and t.get("sidewalk") not in ("yes", "both", "left", "right")
        ):
            continue
        name = t.get("name", "")
        label = names.setdefault(name, len(names))
        p = None
        for n in w.nodes:
            if not n.location.valid():
                p = None
                continue
            x = round((n.lon - lon) * scale, 1)
            y = round((lat - n.lat) * 111320, 1)
            if abs(x) > 10500 or abs(y) > 10500:
                p = None
                continue
            i = points.setdefault(n.ref, (len(points), x, y))[0]
            if p is not None and p != i:
                edges.append((p, i, label))
            p = i
    a = np.array(edges, dtype="i")
    xy = np.array(list(points.values()), dtype="f")[:, 1:]
    graph = csr_matrix((np.ones(len(a)), (a[:, 0], a[:, 1])), shape=(len(xy),) * 2)
    _, comp = connected_components(graph, directed=False)
    mask = comp == np.bincount(comp).argmax()
    a = a[mask[a[:, 0]]]
    a[:, :2] = (mask.cumsum() - 1)[a[:, :2]]
    print(city, mask.sum(), len(a), flush=True)
    np.savez("data/" + city, xy=xy[mask], edges=a)
    json.dump(list(names), open("data/" + city + ".json", "w"), ensure_ascii=False)


for c in sys.argv[1:]:
    build(c)
