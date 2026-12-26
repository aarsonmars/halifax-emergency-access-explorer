"""Drive-time engine: speed model, address snapping and shortest paths."""
import json
from pathlib import Path

import numpy as np
from pyproj import Transformer
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree
from shapely import STRtree, linestrings, points as mkpoints, line_locate_point, length as geom_length

ROOT = Path(__file__).resolve().parents[1]
INT = ROOT / "data" / "interim"
UTM = Transformer.from_crs(4326, 32620, always_xy=True)

# Posted limit assumed where OpenStreetMap has none (km/h): (urban, rural).
# Nova Scotia's general limits are 50 km/h in built-up areas and 80 km/h
# elsewhere; smaller rural roads are set lower because many are narrow or gravel.
DEFAULT_LIMIT = {0: (100, 100), 1: (90, 90), 2: (50, 80), 3: (50, 80), 4: (50, 70),
                 5: (50, 60), 6: (50, 50), 7: (30, 30)}
RAMP_LIMIT = 60
# Share of the posted limit actually averaged over a trip, by road class. This
# absorbs junctions, turns and hills; signals are not modelled separately because
# OpenStreetMap records them unevenly.
CLASS_FACTOR = {0: 1.0, 1: 1.0, 2: .90, 3: .90, 4: .85, 5: .75, 6: .70, 7: .70}
GENERAL_FACTOR = 0.85   # general traffic relative to emergency running speed
OFFROAD_KMH = 20.0      # driveway or private lane between road and address point
BRIDGES = {"macdonald": "Angus L. MacDonald Bridge", "mackay": "A. Murray MacKay Bridge"}


class Network:
    def __init__(self, urban_xy=None, urban_flag=None):
        g = np.load(INT / "graph.npz")
        self.g = {k: g[k] for k in g.files}
        self.names = json.loads((INT / "edge_names.json").read_text())
        self.n = len(g["lon"])
        self.nx, self.ny = UTM.transform(g["lon"], g["lat"])
        sx, sy = UTM.transform(g["shp"][:, 0], g["shp"][:, 1])
        self.shape_xy = np.column_stack([sx, sy])
        self.ptr = g["shp_ptr"]
        idx = np.repeat(np.arange(len(self.ptr) - 1), np.diff(self.ptr))
        self.lines = linestrings(self.shape_xy, indices=idx)
        mid = (self.ptr[:-1] + self.ptr[1:]) // 2
        self.edge_urban = np.zeros(len(self.lines), int)
        if urban_xy is not None:
            t = cKDTree(urban_xy)
            d, i = t.query(self.shape_xy[np.minimum(mid, len(sx) - 1)])
            self.edge_urban = np.where(d < 2000, np.asarray(urban_flag)[i], 0)
        self.base = self._base_speed()
        # Snap only to roads that belong to the connected main network, so an
        # isolated private lane cannot strand an address.
        M = self.matrix(self.edge_seconds())
        _, lab = connected_components(M, directed=True, connection="strong")
        main = lab == np.bincount(lab).argmax()
        self.main_nodes = main
        self.main_edges = np.nonzero(main[g["a"]] & main[g["b"]])[0]
        self.tree = STRtree(self.lines[self.main_edges])

    def _base_speed(self):
        g = self.g
        lim = g["limit"].astype(float)
        dflt = np.array([DEFAULT_LIMIT[c][0 if u else 1] for c, u in zip(g["cls"], self.edge_urban)], float)
        ramp = (g["use"] == 1)
        dflt[ramp] = np.minimum(dflt[ramp], RAMP_LIMIT)
        lim = np.where(lim > 0, np.minimum(lim, 110), dflt)
        return lim * np.array([CLASS_FACTOR[c] for c in g["cls"]])

    def edge_seconds(self, factor=1.0, closed=()):
        t = self.g["length"] / (self.base * factor / 3.6)
        for name in closed:
            t = np.where(self.is_named(BRIDGES[name]), np.inf, t)
        return t

    def is_named(self, name):
        ways = {int(k) for k, v in self.names.items() if name in v}
        return np.isin(self.g["way"], list(ways))

    def matrix(self, t):
        ok = np.isfinite(t)
        a, b, w = self.g["a"][ok], self.g["b"][ok], t[ok]
        o = np.lexsort((w, b, a)); a, b, w = a[o], b[o], w[o]
        first = np.r_[True, (a[1:] != a[:-1]) | (b[1:] != b[:-1])]
        return csr_matrix((np.maximum(w[first], 1e-3), (a[first], b[first])), shape=(self.n, self.n))

    def snap(self, x, y):
        """Nearest road edge, the reverse edge if two-way, position along it, offset."""
        p = mkpoints(np.asarray(x), np.asarray(y))
        q, d = self.tree.query_nearest(p, return_distance=True, all_matches=False)
        e = np.empty(len(p), int); off = np.empty(len(p))
        e[q[0]] = self.main_edges[q[1]]; off[q[0]] = d
        L = self.lines[e]
        f = line_locate_point(L, p) / np.maximum(geom_length(L), 1e-6)
        if not hasattr(self, "rev"):
            key = {}
            g = self.g
            for i, (a, b, w, l) in enumerate(zip(g["a"], g["b"], g["way"], g["length"])):
                key[(a, b, w, l)] = i
            self.rev = np.array([key.get((b, a, w, l), -1) for a, b, w, l in zip(g["a"], g["b"], g["way"], g["length"])])
        return dict(edge=e, rev=self.rev[e], f=f, off=off)

    def from_source(self, snap, i, t, M):
        """Seconds from snapped source i to every node (leave in either legal direction)."""
        out = np.full(self.n, np.inf)
        e, r, f = snap["edge"][i], snap["rev"][i], snap["f"][i]
        seeds = [(self.g["b"][e], (1 - f) * t[e])]
        if r >= 0:
            seeds.append((self.g["a"][e], f * t[r]))
        for node, s in seeds:
            if np.isfinite(s):
                out = np.minimum(out, s + dijkstra(M, directed=True, indices=node))
        return out

    def at_points(self, D, snap, t, to_point=True):
        """Seconds at snapped points given node times D (from source, or to it)."""
        g = self.g
        e, r, f = snap["edge"], snap["rev"], snap["f"]
        a, b = g["a"][e], g["b"][e]
        tr = np.where(r >= 0, t[np.maximum(r, 0)], np.inf)
        with np.errstate(invalid="ignore"):
            if to_point:
                v = np.minimum(D[a] + f * t[e], np.where(r >= 0, D[b] + (1 - f) * tr, np.inf))
            else:
                v = np.minimum(D[b] + (1 - f) * t[e], np.where(r >= 0, D[a] + f * tr, np.inf))
        return v + snap["off"] / (OFFROAD_KMH / 3.6)
