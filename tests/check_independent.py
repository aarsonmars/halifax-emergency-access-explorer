#!/usr/bin/env python3
"""Recompute the headline findings with a different routing engine.

Valhalla (its own speeds, turn costs and restrictions) drives from every station
to a population-weighted random sample of civic addresses. Nothing here uses
src/network.py. Needs: pip install pyvalhalla==3.6.3 numpy pandas
"""
import json
import sys
import tarfile
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import valhalla

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 4000
R = json.loads((OUT / "results.json").read_text())
fails = n = 0


def ok(name, cond, note=""):
    global fails, n
    n += 1; fails += not cond; print(("PASS  " if cond else "FAIL  ") + name + (f"  [{note}]" if note else ""))


# ---- raw files
db = pd.read_csv(RAW / "census_db.csv", dtype={"DBUID": str}); st = pd.read_csv(RAW / "stations.csv"); civ = pd.read_csv(RAW / "civic_points.csv.gz")
ok("census blocks: 3,504 in 610 dissemination areas", len(db) == 3504 and db.DBUID.str[:8].nunique() == 610)
ok("census population 440,072", db.POP.sum() == 440072)
ok("civic addresses 159,230", len(civ) == 159230)
ok("51 stations: 22 crewed 24/7, 7 weekday, 22 volunteer", st.staffing.value_counts().to_dict() == {"crew24": 22, "volunteer": 22, "weekday": 7})
ok("staffing agrees with HRM's web listing", all((t == "Volunteer") == (m == "volunteer") for t, m in zip(st.hrm_type, st.staffing)))
ok("modelled + excluded residents = census total", abs(R["population"] + sum(json.loads((OUT / "app.json").read_text())["meta"]["excluded"].values()) - 440072) <= 3)

# ---- sample addresses in proportion to population (allocation file from build_population.py)
P = pd.read_pickle(ROOT / "data" / "interim" / "points.pkl"); P = P[~P.prime.isin(["EN", "EL", "LN", "ML", "MU"])]
S = P.sample(N, weights="pop", replace=True, random_state=7)
with tempfile.TemporaryDirectory() as tmp:
    with tarfile.open(RAW / "osm_roads_ns_valhalla.tar.xz") as tf:
        tf.extractall(tmp, filter="data")
    act = valhalla.Actor(valhalla.get_config(tile_dir=tmp, tile_extract=""))
    stations = pd.concat([st, pd.DataFrame([dict(station=1, lon=-63.69888, lat=44.72596, staffing="planned")])], ignore_index=True)
    src = [dict(lat=float(a), lon=float(b)) for a, b in zip(stations.lat, stations.lon)]; tgt = [dict(lat=float(a), lon=float(b)) for a, b in zip(S.lat, S.lon)]
    T = np.full((len(src), N), 1e6)
    for i in range(0, N, 40):
        for k in range(0, len(src), 26):
            m = act.matrix(dict(sources=src[k:k + 26], targets=tgt[i:i + 40], costing="auto"))["sources_to_targets"]
            T[k:k + 26, i:i + 40] = [[1e6 if c["time"] is None else c["time"] for c in row] for row in m]
scale = P["pop"].sum() / N; ids = stations.station.tolist()


def arrive(change, night):
    A = np.full(N, 1e9)
    for i, (s, m) in enumerate(zip(ids, stations.staffing)):
        m = change.get(s, m)
        if m == "planned":
            continue
        A = np.minimum(A, 90 + (90 if m == "crew24" or (m == "weekday" and not night) else 360) + T[i])
    return A


def versus(name, mine, theirs, tol):
    ok(f"{name}: site {theirs:,.0f} | Valhalla sample {mine:,.0f}", abs(mine - theirs) <= tol * theirs, f"{100 * (mine - theirs) / theirs:+.1f}%")


day, night = arrive({}, False), arrive({}, True); before = arrive({50: "weekday", 65: "crew24"}, True); plan = arrive({1: "crew24"}, True)
versus("residents who wait longer after hours", scale * (night - day >= 60).sum(), R["clock"]["later"], .10)
versus("14 Dec crew move, reached sooner", scale * (night - before <= -60).sum(), R["scenarios"]["dec14"]["sooner"], .12)
versus("14 Dec crew move, reached later", scale * (night - before >= 60).sum(), R["scenarios"]["dec14"]["later"], .12)
versus("West Bedford opening, reached sooner", scale * (plan - night <= -60).sum(), R["scenarios"]["plan"]["vs_today"]["sooner"], .12)
versus("average added wait after hours (s)", (night - day)[night - day >= 60].mean(), R["clock"]["later_avg"] * 60, .06)
for nm, A, r in (("weekday daytime", day, R["day"]), ("nights", night, R["night"])):
    v = 100 * (A <= 480).mean(); ok(f"within 8 minutes, {nm}: site {r['within'][0]}% | Valhalla {v:.1f}%", abs(v - r["within"][0]) <= 6)
print(f"{n - fails}/{n} passed"); sys.exit(1 if fails else 0)
