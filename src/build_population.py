#!/usr/bin/env python3
"""Step 2. Put 2021 census residents on real civic addresses.

Each dissemination block's population is shared equally among the civic address
points inside that block. Blocks with residents but no usable address point keep
their population at Statistics Canada's representative point.
Every point also inherits its community (from the address record), its HRFE
response zone and the density of its dissemination area.
Output: data/interim/points.npz + points_meta.json
"""
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely import STRtree, points as mkpoints
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "interim"
UTM = Transformer.from_crs(4326, 32620, always_xy=True)
URBAN_DENSITY = 100.0  # people per km2: HRM's urban/rural threshold


def load(name):
    return json.loads(gzip.open(RAW / name).read())


def to_poly(rings):
    """Even-odd assembly of Esri rings (outer rings and holes) in UTM."""
    ps = []
    for r in rings:
        if len(r) < 4:
            continue
        x, y = UTM.transform([p[0] for p in r], [p[1] for p in r])
        p = Polygon(zip(x, y))
        ps.append(p if p.is_valid else p.buffer(0))
    ps.sort(key=lambda p: -p.area)
    g = ps[0] if ps else Polygon()
    for p in ps[1:]:
        g = g.symmetric_difference(p)
    return g


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    db = pd.read_csv(RAW / "census_db.csv", dtype={"DBUID": str}).sort_values("DBUID").reset_index(drop=True)
    db["DAUID"] = db.DBUID.str[:8]
    age = pd.read_csv(RAW / "census_da_age.csv", dtype={"DAUID": str}).set_index("DAUID")
    polys = {d["DBUID"]: to_poly(d["rings"]) for d in load("census_db_polygons.json.gz")}
    geoms = [polys[i] for i in db.DBUID]
    civ = pd.read_csv(RAW / "civic_points.csv.gz")
    cx, cy = UTM.transform(civ.lon.values, civ.lat.values)
    pts = mkpoints(cx, cy)
    tree = STRtree(geoms)
    pi, gi = tree.query(pts, predicate="intersects")
    owner = np.full(len(civ), -1)
    owner[pi[::-1]] = gi[::-1]
    miss = np.nonzero(owner < 0)[0]
    near, dist = tree.query_nearest(pts[miss], return_distance=True, all_matches=False)
    ok = dist <= 60  # address points a few metres outside a simplified block edge
    owner[miss[near[0][ok]]] = near[1][ok]
    print("addresses", len(civ), "outside blocks", len(miss), "recovered", ok.sum(), "dropped", (owner < 0).sum())

    civ["db"] = owner
    civ["x"], civ["y"] = cx, cy
    civ = civ[civ.db >= 0]
    n_in = civ.groupby("db").size()
    db["n_addr"] = n_in.reindex(range(len(db))).fillna(0).astype(int)
    civ["pop"] = db.POP.values[civ.db] / db.n_addr.values[civ.db]
    lone = db[(db.POP > 0) & (db.n_addr == 0)]
    lx, ly = UTM.transform(lone.LON.values, lone.LAT.values)
    gt = STRtree(pts)
    nn = gt.nearest(mkpoints(lx, ly))
    raw_gsa = pd.read_csv(RAW / "civic_points.csv.gz").gsa_name.values
    extra = pd.DataFrame(dict(lon=lone.LON.values, lat=lone.LAT.values, gsa_name=raw_gsa[nn], add_loc="REP",
                              db=lone.index.values, x=lx, y=ly, pop=lone.POP.values))
    P = pd.concat([civ, extra], ignore_index=True)
    print("blocks with residents but no address:", len(lone), "population", lone.POP.sum())

    da = db.groupby("DAUID").agg(pop=("POP", "sum"), area=("AREA", "sum"))
    dens = (da["pop"] / da["area"])
    P["dauid"] = db.DAUID.values[P.db]
    P["density"] = dens.reindex(P.dauid).values
    P["urban"] = (P.density >= URBAN_DENSITY).astype(int)
    a = age.reindex(P.dauid)
    share = (a.AGE_65_OVER / a.AGE_TOTAL).fillna(age.AGE_65_OVER.sum() / age.AGE_TOTAL.sum()).values
    P["pop65"] = P["pop"] * share

    zones = load("fire_response_zones.json.gz")
    zt = STRtree([to_poly(z["rings"]) for z in zones])
    pi, gi = zt.query(mkpoints(P.x.values, P.y.values), predicate="intersects")
    zone = np.full(len(P), -1); zone[pi] = gi
    P["prime"] = [zones[i]["PRIME"] if i >= 0 else "" for i in zone]

    P.gsa_name = P.gsa_name.str.title().str.replace(r"\bMcg", "McG", regex=True).str.replace(" And ", " and ").str.replace(" Of ", " of ")
    P.to_pickle(OUT / "points.pkl")
    meta = dict(addresses=int(len(civ)), rep_points=int(len(lone)), rep_point_population=int(lone.POP.sum()),
                population=int(db.POP.sum()), blocks=len(db), das=int(db.DAUID.nunique()),
                urban_population=int(round(P.loc[P.urban == 1, "pop"].sum())),
                seniors=int(round(P.pop65.sum())), address_points_total=len(owner), address_points_dropped=int((owner < 0).sum()))
    (OUT / "points_meta.json").write_text(json.dumps(meta, indent=1))
    print(meta, "check", P["pop"].sum())
    print(P.groupby("prime")["pop"].agg(["sum", "size"]).round().sort_values("sum").head(12))
    print(P[P.prime.isin(["EL", "EN", "LN", "ML", "MU", ""])].groupby(["prime", "gsa_name"])["pop"].sum().round())
    dbs = db.assign(d=db.AREA)
    big = dbs[dbs.POP > 0].nlargest(10, "AREA")[["DBUID", "POP", "AREA", "n_addr"]]; print(big)


if __name__ == "__main__":
    main()
