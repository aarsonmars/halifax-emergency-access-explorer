"""Read Valhalla 3.6 routing tiles (built from OpenStreetMap) into plain arrays.

Only the fixed-width parts needed for drive-time analysis are decoded: node
positions, directed edges, posted limits, way ids and names. Bit layouts follow
valhalla/baldr (graphtileheader.h, nodeinfo.h, directededge.h, edgeinfo.h).
tests/check_graph.py compares the result with Valhalla's own engine.
"""
from pathlib import Path
import numpy as np

NODE, TRANS, EDGE = 32, 8, 48
LEVEL_SIZE = {0: 4.0, 1: 1.0, 2: 0.25}


def bits(a, start, n):
    return (a >> np.uint64(start)) & np.uint64((1 << n) - 1)


def read_header(buf):
    w = np.frombuffer(buf, "<u8", 34)
    ll = np.frombuffer(buf, "<f4", 2, 8)
    gid = int(w[0]) & ((1 << 46) - 1)
    counts = int(w[5])
    return dict(graphid=gid, base=(float(ll[0]), float(ll[1])),
                version=bytes(buf[16:32]).split(b"\0")[0].decode(),
                nodes=counts & 0x1FFFFF, edges=(counts >> 21) & 0x1FFFFF,
                word6=int(w[6]), words=w)


def varint_shape(b):
    """Valhalla 'encoded7' polyline: zigzag-delta varints, lat/lon x 1e6."""
    out, i, lat, lon, n = [], 0, 0, 0, len(b)

    def nxt(i):
        r = s = 0
        while True:
            c = b[i]; i += 1
            r |= (c & 0x7F) << s; s += 7
            if c < 0x80:
                break
        return (~(r >> 1) if r & 1 else r >> 1), i
    while i < n:
        d, i = nxt(i); lat += d
        d, i = nxt(i); lon += d
        out.append((lon / 1e6, lat / 1e6))
    return out


def read_tile(path: Path):
    buf = path.read_bytes()
    h = read_header(buf)
    return buf, h
