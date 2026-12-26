#!/usr/bin/env python3
"""Step 1. Turn the OpenStreetMap routing tiles into a compact drive graph.

Input : data/raw/osm_roads_ns_valhalla.tar.xz (OSM extract of 28 Sep 2026)
Output: data/interim/graph.npz + data/interim/edge_names.json

The study window is larger than HRM so that drives to Windsor, Truro and
Sherbrooke are not cut off at the municipal boundary.
"""
import json
import tarfile
from pathlib import Path

import numpy as np

from graph_tiles import EDGE, NODE, TRANS, bits, read_header, varint_shape

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "osm_roads_ns_valhalla.tar.xz"
OUT = ROOT / "data" / "interim"
BBOX = (-64.60, 44.20, -61.70, 45.70)  # lon/lat window
HDR = 272
SHORTCUT_BIT = 60  # set on every edge without an OSM way id, and on no other edge


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    node_ix, lon, lat = {}, [], []
    trans, edges, shapes, names = [], [], [], {}
    with tarfile.open(RAW, "r:xz") as tf:
        for m in tf:
            if not m.name.endswith(".gph"):
                continue
            buf = tf.extractfile(m).read()
            h = read_header(buf)
            assert h["version"].startswith("3.6"), h["version"]
            nn, ne = h["nodes"], h["edges"]
            nt = h["word6"] & ((1 << 22) - 1)
            base = h["graphid"]
            n = np.frombuffer(buf, "<u8", nn * 4, HDR).reshape(-1, 4)
            la = h["base"][1] + bits(n[:, 0], 0, 22) * 1e-6 + bits(n[:, 0], 22, 4) * 1e-7
            lo = h["base"][0] + bits(n[:, 0], 26, 22) * 1e-6 + bits(n[:, 0], 48, 4) * 1e-7
            ei = bits(n[:, 1], 0, 21).astype(int)
            ec = bits(n[:, 1], 21, 7).astype(int)
            ti = bits(n[:, 2], 0, 21).astype(int)
            tc = bits(n[:, 2], 21, 3).astype(int)
            t = np.frombuffer(buf, "<u8", nt, HDR + NODE * nn)
            e = np.frombuffer(buf, "<u8", ne * 6, HDR + NODE * nn + TRANS * nt).reshape(-1, 6)
            eio = int(h["words"][13]) & 0xFFFFFFFF
            txt = int(h["words"][13]) >> 32
            inb = (lo >= BBOX[0]) & (lo <= BBOX[2]) & (la >= BBOX[1]) & (la <= BBOX[3])
            for i in np.nonzero(inb)[0]:
                gid = base | (int(i) << 25)
                node_ix[gid] = len(lon)
                lon.append(float(lo[i])); lat.append(float(la[i]))
                for k in range(ti[i], ti[i] + tc[i]):
                    trans.append((gid, int(t[k]) & ((1 << 46) - 1)))
                for k in range(ei[i], ei[i] + ec[i]):
                    w = [int(x) for x in e[k]]
                    if (w[5] >> SHORTCUT_BIT) & 1:            # shortcut edge: duplicates base edges
                        continue
                    if not (w[3] & 1):              # no car access in this direction
                        continue
                    o = eio + (w[1] & ((1 << 25) - 1))
                    inner = np.frombuffer(buf, "<u4", 3, o)
                    way = int(inner[0]) | (int(inner[1]) >> 24) << 32
                    limit = (int(inner[1]) >> 16) & 0xFF
                    nc = int(inner[2]) & 0xF
                    ssz = (int(inner[2]) >> 4) & 0xFFFF
                    way |= ((int(inner[2]) >> 20) & 0xFF) << 40
                    ni = np.frombuffer(buf, "<u4", nc, o + 12)
                    nm = []
                    for q in ni:
                        off = txt + (int(q) & 0xFFFFFF)
                        if (int(q) >> 29) & 1:      # tagged (non-name) value
                            continue
                        nm.append(bytes(buf[off:buf.index(b"\0", off)]).decode("utf8", "replace"))
                    shp = varint_shape(buf[o + 12 + 4 * nc:o + 12 + 4 * nc + ssz])
                    if not (w[0] >> 61) & 1:
                        shp = shp[::-1]
                    edges.append((gid, w[0] & ((1 << 46) - 1), (w[4] >> 32) & 0xFFFFFF, w[2] & 0xFF,
                                  limit, (w[2] >> 54) & 7, (w[2] >> 40) & 63, (w[2] >> 50) & 0xF,
                                  way))
                    shapes.append(shp)
                    if nm:
                        names[way] = nm
    # Merge nodes that are the same junction on different hierarchy levels.
    parent = list(range(len(lon)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for a, b in trans:
        if a in node_ix and b in node_ix:
            ra, rb = find(node_ix[a]), find(node_ix[b])
            parent[max(ra, rb)] = min(ra, rb)
    root = np.array([find(i) for i in range(len(lon))])
    uniq, new = np.unique(root, return_inverse=True)
    keep = [i for i, x in enumerate(edges) if x[0] in node_ix and x[1] in node_ix]
    E = [edges[i] for i in keep]
    S = [shapes[i] for i in keep]
    ptr = np.cumsum([0] + [len(s) for s in S])
    np.savez_compressed(
        OUT / "graph.npz", lon=np.array(lon)[uniq], lat=np.array(lat)[uniq],
        a=np.array([new[node_ix[x[0]]] for x in E]), b=np.array([new[node_ix[x[1]]] for x in E]),
        length=np.array([x[2] for x in E]), osm_speed=np.array([x[3] for x in E]), limit=np.array([x[4] for x in E]),
        cls=np.array([x[5] for x in E]), use=np.array([x[6] for x in E]), density=np.array([x[7] for x in E]),
        way=np.array([x[8] for x in E]),
        shp_ptr=ptr, shp=np.round(np.concatenate([np.array(s) for s in S]), 6))
    (OUT / "edge_names.json").write_text(json.dumps({str(k): v for k, v in names.items()}))
    print(f"nodes {len(uniq):,}  directed edges {len(E):,}")


if __name__ == "__main__":
    main()
