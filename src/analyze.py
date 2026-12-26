#!/usr/bin/env python3
"""Step 3. Drive times, first-crew arrival, hospital access and web exports.

The published unit is a small hexagon (about 200 m from centre to corner). Only
hexagons that contain residents are kept, so empty forest is never coloured as
if somebody lived there. A hexagon's drive time from a station is the average
over the residents' addresses inside it.
"""
import datetime as dt
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse.csgraph import dijkstra

from network import CLASS_FACTOR, DEFAULT_LIMIT, GENERAL_FACTOR, INT, OFFROAD_KMH, ROOT, UTM, Network

RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed"
AS_OF = "December 2026"
DISPATCH, TURNOUT_CREW, TURNOUT_VOL = 90, 90, 360      # s, council targets (fire calls)
BANDS = [480, 780, 1050]                                # 8, 13 and 17.5 minutes
HEX_R = 200.0                                           # m on the ground at LAT0
LAT0 = 44.70
MAX_OFFROAD = 1000.0                                    # m; beyond this no usable road in the data
OTHER_DEPT = {"EN": "Enfield", "EL": "Elmsdale", "LN": "Lantz", "ML": "Milford", "MU": "Mount Uniacke"}
PLANNED = dict(station=1, name="West Bedford (new)", address="10 Science Park Drive, Bedford",
               lon=-63.69888, lat=44.72596)
R_EARTH = 6378137.0


def merc(lon, lat):
    return np.radians(lon) * R_EARTH, np.log(np.tan(np.pi / 4 + np.radians(lat) / 2)) * R_EARTH


HEX_S = HEX_R / np.cos(np.radians(LAT0))                # hexagon size in Web Mercator metres


def to_hex(lon, lat):
    X, Y = merc(lon, lat)
    q, r = (np.sqrt(3) / 3 * X - Y / 3) / HEX_S, (2 / 3 * Y) / HEX_S
    s = -q - r
    rq, rr, rs = np.round(q), np.round(r), np.round(s)
    dq, dr, ds = abs(rq - q), abs(rr - r), abs(rs - s)
    fq, fr = (dq > dr) & (dq > ds), ~((dq > dr) & (dq > ds)) & (dr > ds)
    rq = np.where(fq, -rr - rs, rq); rr = np.where(fr, -rq - rs, rr)
    return rq.astype(int), rr.astype(int)


def wmean(v, w, g, n):
    return np.bincount(g, v * w, n) / np.maximum(np.bincount(g, w, n), 1e-12)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    P = pd.read_pickle(INT / "points.pkl")
    net = Network(P[["x", "y"]].values, P.urban.values)
    snap = net.snap(P.x.values, P.y.values)
    P["off"] = snap["off"]
    st = pd.read_csv(RAW / "stations.csv")
    st = pd.concat([st, pd.DataFrame([dict(PLANNED, hrm_type="Planned", staffing_label="24-hour composite (planned)", staffing="planned",
                    staffing_source="HRM Audit & Finance report 20 Nov 2026: building Ready for Take-Over 17 Dec 2026; career staffing planned Feb-Mar 2027 (MLA Rick Burns, 27 Nov 2026); staffing model assumed 24-hour")])], ignore_index=True)

    # ---------- station to address, emergency running speed
    t = net.edge_seconds(); M = net.matrix(t)
    ss = net.snap(*UTM.transform(st.lon.values, st.lat.values))
    T = np.array([net.at_points(net.from_source(ss, i, t, M), snap, t) for i in range(len(st))])

    # ---------- address to emergency department, general traffic, by bridge state
    ed = pd.read_csv(RAW / "hospitals.csv")
    pay = [i for i, w in enumerate(net.g["way"]) if "Payzant Drive" in net.names.get(str(w), [])]
    ll = np.concatenate([net.g["shp"][net.ptr[i]:net.ptr[i + 1]] for i in pay])
    ed.loc[ed.id == "windsor", ["lon", "lat"]] = np.round(ll.mean(0), 5)
    es = net.snap(*UTM.transform(ed.lon.values, ed.lat.values))
    states = {"open": (), "macdonald": ("macdonald",), "mackay": ("mackay",), "both": ("macdonald", "mackay")}
    H = {}
    for k, closed in states.items():
        tg = net.edge_seconds(GENERAL_FACTOR, closed)
        MR = net.matrix(tg).T.tocsr()
        rows = []
        for i in range(len(ed)):
            # reverse search: seconds from every node to the hospital
            e, r, f = es["edge"][i], es["rev"][i], es["f"][i]
            D = f * tg[e] + dijkstra(MR, indices=net.g["a"][e])
            if r >= 0:
                D = np.minimum(D, (1 - f) * tg[r] + dijkstra(MR, indices=net.g["b"][e]))
            rows.append(net.at_points(D, snap, tg, to_point=False))
        H[k] = np.array(rows)

    # ---------- hexagons
    q, r = to_hex(P.lon.values, P.lat.values)
    P["q"], P["r"] = q, r
    P["other"] = P.prime.isin(OTHER_DEPT).astype(int)
    P["noroad"] = (P.off > MAX_OFFROAD).astype(int)
    live = (P["pop"] > 0).values
    excluded = dict(other_department=float(P.loc[P.other == 1, "pop"].sum()),
                    no_road=float(P.loc[(P.noroad == 1) & (P.other == 0), "pop"].sum()))
    use = live & (P.other == 0).values & (P.noroad == 0).values
    keys = pd.MultiIndex.from_arrays([P.q[use], P.r[use]])
    codes, uniq = keys.factorize(sort=True)
    n = len(uniq); w = P["pop"].values[use]
    hx = pd.DataFrame(dict(q=[a for a, _ in uniq], r=[b for _, b in uniq]))
    hx["pop"] = np.bincount(codes, w, n); hx["pop65"] = np.bincount(codes, P.pop65.values[use], n)
    hx["urban"] = (wmean(P.urban.values[use], w, codes, n) >= .5).astype(int)
    com = P[use].assign(h=codes).groupby(["h", "gsa_name"])["pop"].sum().reset_index().sort_values(["h", "pop"]).groupby("h").tail(1).set_index("h")
    hx["com"] = com.gsa_name.reindex(range(n)).values
    TH = np.array([wmean(x[use], w, codes, n) for x in T])
    HH = {k: np.array([wmean(np.minimum(x[use], 6 * 3600), w, codes, n) for x in v]) for k, v in H.items()}
    order = np.lexsort((hx.q, hx.r)); hx = hx.iloc[order].reset_index(drop=True); TH = TH[:, order]
    HH = {k: v[:, order] for k, v in HH.items()}
    inv = np.empty(n, int); inv[order] = np.arange(n); codes = inv[codes]

    # representative address per hexagon for the in-browser "new station" search
    Tu = T[:, use]
    err = np.abs(np.minimum(Tu, 3600) - np.minimum(TH[:, codes], 3600)).mean(0)
    rep = pd.DataFrame(dict(h=codes, err=err, i=np.nonzero(use)[0])).sort_values(["h", "err"]).groupby("h").head(1).set_index("h").i.reindex(range(n)).values

    # ---------- exports
    THr = np.round(TH).astype(int)
    crew = (st.staffing == "crew24").values
    near = []
    for h in range(n):
        o = np.argsort(THr[:, h])
        keep = list(o[:9])
        keep += [s for s in o if crew[s] and s not in keep][:max(0, 5 - sum(crew[keep]))]
        near.append([[int(s), int(THr[s, h])] for s in sorted(keep, key=lambda s: THr[s, h])])
    coms = sorted(hx.com.unique()); ci = {c: i for i, c in enumerate(coms)}
    Hr = {k: np.round(v).astype(int) for k, v in HH.items()}
    others = [i for i, x in enumerate(ed.id) if x not in ("infirmary", "dartmouth", "cobequid")]
    ix = {k: i for i, k in enumerate(ed.id)}
    oth = np.array([Hr["open"][i] for i in others])
    hexes = dict(
        size=HEX_S, communities=coms, q=hx.q.tolist(), r=hx.r.tolist(),
        pop=np.round(hx["pop"], 1).tolist(), pop65=np.round(hx.pop65, 1).tolist(), urban=hx.urban.tolist(),
        com=[ci[c] for c in hx.com], st=[[x for p in row for x in p] for row in near],
        inf=Hr["open"][ix["infirmary"]].tolist(), dart=Hr["open"][ix["dartmouth"]].tolist(),
        cob=Hr["open"][ix["cobequid"]].tolist(), oth=oth.min(0).tolist(), othId=[int(others[i]) for i in oth.argmin(0)],
        **{f"{a}_{k}": (Hr[k][ix[b]] - Hr["open"][ix[b]]).tolist() for k in ("macdonald", "mackay", "both")
           for a, b in (("inf", "infirmary"), ("dart", "dartmouth"), ("cob", "cobequid"))})
    (OUT / "hexes.json").write_text(json.dumps(hexes, separators=(",", ":")))
    np.savez_compressed(INT / "hex_full.npz", TH=TH, rep=rep, codes=codes, use=use, **{f"H_{k}": v for k, v in HH.items()})
    np.savez_compressed(INT / "address_times.npz", T=T.astype("f4"), **{f"H_{k}": v.astype("f4") for k, v in H.items()})
    hx.to_pickle(INT / "hexes.pkl")

    stations = [dict(id=int(s.station), name=s["name"], address=s.address, lon=round(s.lon, 6), lat=round(s.lat, 6), type=s.hrm_type,
                     label=s.staffing_label, staffing=s.staffing, source=s.staffing_source) for _, s in st.iterrows()]
    eds = [dict(id=e.id, name=e["name"], short=e.short, lon=round(e.lon, 5), lat=round(e.lat, 5), community=e.community,
                open=[int(e.open_from), int(e.open_to)]) for _, e in ed.iterrows()]

    # community label points
    U = P[use]
    lab = U.assign(wx=U.lon * U["pop"], wy=U.lat * U["pop"]).groupby("gsa_name")[["wx", "wy", "pop"]].sum()
    lab = {c: [round(v.wx / v["pop"], 4), round(v.wy / v["pop"], 4)] for c, v in lab.iterrows()}

    # fire log: how many fires start while weekday crews are off duty
    f = pd.DataFrame(json.loads(gzip.open(RAW / "fire_cause_origin.json.gz").read()))
    ts = pd.to_datetime(f.INCIDENT_DATETIME, unit="ms")          # stored as local clock time (see docs/data-audit.md)
    day = (ts.dt.weekday < 5) & (ts.dt.hour * 60 + ts.dt.minute >= 420) & (ts.dt.hour * 60 + ts.dt.minute < 1050)
    struct = f.FINAL_INCIDENT_TYPE == "FIRE STRUCTURE"
    fires = dict(total=len(f), off_hours=int((~day).sum()), structure=int(struct.sum()), structure_off_hours=int((struct & ~day).sum()),
                 first=str(ts.min().date()), last=str(ts.max().date()),
                 off_hours_share_of_week=round(100 * (1 - 52.5 / 168), 1), by_hour=ts[struct].dt.hour.value_counts().sort_index().reindex(range(24), fill_value=0).tolist())

    meta = dict(built=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), as_of=AS_OF,
                dispatch=DISPATCH, turnout_crew=TURNOUT_CREW, turnout_volunteer=TURNOUT_VOL, bands=BANDS,
                population_total=int(P["pop"].sum().round()), population_modelled=int(round(hx["pop"].sum())), excluded={k: round(v) for k, v in excluded.items()},
                hexes=n, addresses=int((P.add_loc != "REP").sum()), hex_radius_m=HEX_R, fires=fires, labels=lab,
                speed=dict(default_limit=DEFAULT_LIMIT, class_factor=CLASS_FACTOR, general_factor=GENERAL_FACTOR,
                           offroad_kmh=OFFROAD_KMH))
    (OUT / "app.json").write_text(json.dumps(dict(meta=meta, stations=stations, eds=eds), separators=(",", ":"), ensure_ascii=False))
    export_graph(net, t, snap, rep, P)
    for p in sorted(OUT.glob("*.json")):
        raw = p.read_bytes(); print(p.name, len(raw), "gz", len(gzip.compress(raw, 9)))
    print("hexes", n, "modelled", hx["pop"].sum(), excluded, fires)


def export_graph(net, t, snap, rep, P):
    """Compact road graph for the browser: HRM window, pass-through nodes merged."""
    g = net.g
    box = (P.lon.min() - .05, P.lat.min() - .05, P.lon.max() + .05, P.lat.max() + .05)
    ok = net.main_nodes & (g["lon"] >= box[0]) & (g["lon"] <= box[2]) & (g["lat"] >= box[1]) & (g["lat"] <= box[3])
    best = {}
    for a, b, s in zip(g["a"], g["b"], t):
        if ok[a] and ok[b] and a != b and s < best.get((a, b), 1e9):
            best[(a, b)] = s
    keep = set(g["a"][snap["edge"][rep]]) | set(g["b"][snap["edge"][rep]])
    out, inn = {}, {}
    for (a, b), s in best.items():
        out.setdefault(a, {})[b] = s; inn.setdefault(b, {})[a] = s
    changed = True
    while changed:                                   # contract nodes that are not real choices
        changed = False
        for v in list(set(out) | set(inn)):
            if v in keep:
                continue
            nb = set(out.get(v, {})) | set(inn.get(v, {}))
            if len(nb) <= 1:                          # dead end with nobody on it
                for x in nb:
                    out.get(x, {}).pop(v, None); inn.get(x, {}).pop(v, None)
                out.pop(v, None); inn.pop(v, None); changed = True
            elif len(nb) == 2:
                for a, sa in list(inn.get(v, {}).items()):
                    for b, sb in list(out.get(v, {}).items()):
                        if a != b and sa + sb < out.setdefault(a, {}).get(b, 1e9):
                            out[a][b] = sa + sb; inn.setdefault(b, {})[a] = sa + sb
                for x in nb:
                    out.get(x, {}).pop(v, None); inn.get(x, {}).pop(v, None)
                out.pop(v, None); inn.pop(v, None); changed = True
    nodes = sorted(set(out) | set(inn) | {x for x in keep if ok[x]})
    ix = {v: i for i, v in enumerate(nodes)}
    A, B, S = [], [], []
    for a in nodes:
        for b, s in sorted(out.get(a, {}).items()):
            A.append(ix[a]); B.append(ix[b]); S.append(round(s * 10))
    e, rv, f = snap["edge"][rep], snap["rev"][rep], snap["f"][rep]
    off = snap["off"][rep] / (OFFROAD_KMH / 3.6)
    ra = [ix.get(x, -1) for x in g["a"][e]]; rb = [ix.get(x, -1) if y >= 0 else -1 for x, y in zip(g["b"][e], rv)]
    sa = np.round((f * t[e] + off) * 10).astype(int).tolist()
    sb = np.round(((1 - f) * np.where(rv >= 0, t[np.maximum(rv, 0)], 0) + off) * 10).astype(int).tolist()
    lon0, lat0 = -65.0, 44.0
    dA = np.diff([0] + A).tolist()
    (OUT / "graph.json").write_text(json.dumps(dict(
        lon0=lon0, lat0=lat0, x=[round((g["lon"][v] - lon0) * 1e4) for v in nodes], y=[round((g["lat"][v] - lat0) * 1e4) for v in nodes],
        dA=dA, b=B, ds=S, ha=ra, hb=rb, sa=sa, sb=sb), separators=(",", ":")))
    print("browser graph: nodes", len(nodes), "edges", len(A))


if __name__ == "__main__":
    main()
