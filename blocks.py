import sys

import numpy as np
import osmium as o

from cities import cities


def build(city):
    lat, lon = cities[city]
    scale = np.cos(np.radians(lat)) * 111320
    shapes = []
    types = []
    proc = (
        o.FileProcessor(".runline/extracts/" + city + ".osm.pbf")
        .with_locations()
        .with_filter(
            o.filter.KeyFilter("building", "natural", "leisure", "waterway", "landuse")
        )
    )
    for w in proc:
        if not w.is_way() or not w.is_closed():
            continue
        t = w.tags
        if "building" in t:
            k = 1
        elif t.get("natural") == "water" or t.get("waterway") == "riverbank":
            k = 2
        elif (
            t.get("leisure") in ("garden", "park", "pitch", "golf_course")
            or t.get("landuse") in ("forest", "grass", "cemetery", "recreation_ground")
            or t.get("natural") in ("wood", "scrub", "grassland")
        ):
            k = 3
        else:
            continue
        n = w.nodes[0]
        if (
            not n.location.valid()
            or abs(n.lon - lon) * scale > 12000
            or abs(n.lat - lat) * 111320 > 12000
        ):
            continue
        pts = [
            (round((n.lon - lon) * scale), round((lat - n.lat) * 111320))
            for n in w.nodes
            if n.location.valid()
        ]
        if len(pts) > 3:
            shapes.append(pts)
            types.append(k)
    idx = np.r_[0, np.cumsum([len(p) for p in shapes])].astype("i")
    a = np.array([p for poly in shapes for p in poly], np.int16)
    np.savez_compressed(
        "data/" + city + "-blocks",
        xy=a,
        idx=idx,
        t=np.array(types, "B"),
        lo=np.minimum.reduceat(a, idx[:-1], axis=0),
        hi=np.maximum.reduceat(a, idx[:-1], axis=0),
    )
    print(city, len(types), flush=True)


for c in sys.argv[1:]:
    build(c)
