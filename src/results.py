#!/usr/bin/env python3
"""Step 4. Published numbers, scenario tables, checks against HRFE's own figures.

Everything here is computed from the same rounded hexagon data the website
loads, so the page and this file must agree (tests/ compares them).
"""
import json

import numpy as np
import pandas as pd

from analyze import BANDS, DISPATCH, INT, OUT, RAW, TURNOUT_CREW, TURNOUT_VOL
from network import GENERAL_FACTOR, UTM, Network

J = json.loads((OUT / "hexes.json").read_text())
APP = json.loads((OUT / "app.json").read_text())
ST = APP["stations"]; ID = [s["id"] for s in ST]
pop, pop65, urban = np.array(J["pop"]), np.array(J["pop65"]), np.array(J["urban"]) == 1
com = np.array(J["communities"])[J["com"]]
N = len(pop)
TT = np.full((len(ST), N), 1e6)
for h, row in enumerate(J["st"]):
    for s, t in zip(row[::2], row[1::2]):
        TT[s, h] = t
TODAY = {s["id"]: s["staffing"] for s in ST}
BEFORE = {50: "weekday", 65: "crew24"}  # staffing before 14 Dec 2026
PLAN = {1: "crew24"}  # West Bedford Station 1 opens


def turnout(model, night):
    if model in ("closed", "planned"):
        return 1e6
    if model == "crew24" or (model == "weekday" and not night):
        return TURNOUT_CREW
    return TURNOUT_VOL


def arrival(change=None, night=False, TT=TT):
    m = {**TODAY, **(change or {})}
    A = DISPATCH + np.array([turnout(m[i], night) for i in ID])[:, None] + TT
    k = A.argmin(0)
    crew = np.array([turnout(m[i], night) == TURNOUT_CREW for i in ID])[k]
    return A[k, np.arange(N)], k, crew


def ppl(mask):
    return int(round(pop[mask].sum()))


def share(mask, base=None):
    base = np.ones(N, bool) if base is None else base
    return round(100 * pop[mask & base].sum() / pop[base].sum(), 1)


def summary(A, crew):
    target = np.where(urban, BANDS[0], np.where(crew, BANDS[1], BANDS[2]))
    return dict(within=[share(A <= b) for b in BANDS], within_urban=[share(A <= b, urban) for b in BANDS],
                within_rural=[share(A <= b, ~urban) for b in BANDS], people_within=[ppl(A <= b) for b in BANDS],
                crew_first=share(crew), crew_first_people=ppl(crew),
                meets_area_target=share(A <= target), meets_urban=share(A <= target, urban), meets_rural=share(A <= target, ~urban),
                median=round(wq(A, pop, .5) / 60, 1), p90=round(wq(A, pop, .9) / 60, 1),
                median_rural=round(wq(A[~urban], pop[~urban], .5) / 60, 1), seniors_over_13=int(round(pop65[A > 780].sum())))


def wq(v, w, q):
    o = np.argsort(v); c = np.cumsum(w[o]); return float(v[o][np.searchsorted(c, q * c[-1])])


def compare(A, B, by=60):
    d = B - A; f, s = d <= -by, d >= by
    top = lambda m: [[c, int(round(v))] for c, v in pd.Series(pop[m]).groupby(com[m]).sum().sort_values(ascending=False).head(6).items()]
    avg = lambda m: round(float((d * pop)[m].sum() / pop[m].sum() / 60), 1) if m.any() else 0
    return dict(sooner=ppl(f), sooner_avg=avg(f), sooner_where=top(f), later=ppl(s), later_avg=avg(s), later_where=top(s),
                resident_minutes=int(round((d * pop).sum() / 60)))


def main():
    D, kd, cd = arrival(night=False); E, ke, ce = arrival(night=True)
    R = dict(population=int(round(pop.sum())), urban_population=ppl(urban), rural_population=ppl(~urban),
             day=summary(D, cd), night=summary(E, ce), clock=compare(D, E))
    R["clock"]["lose_crew_first"] = ppl(cd & ~ce)
    R["travel_only"] = {}
    tn = TT[[i for i, s in enumerate(ST) if s["staffing"] != "planned"]].min(0)
    R["travel_only"] = dict(urban_within_5=share(tn <= 300, urban), rural_within_10=share(tn <= 600, ~urban), all_within=[share(tn <= x) for x in (240, 300, 480, 600, 720)],
                            urban_p90=round(wq(tn[urban], pop[urban], .9)), rural_p90=round(wq(tn[~urban], pop[~urban], .9)))

    # the 14 Dec 2026 crew move and the West Bedford opening, nights and weekends
    a_before = arrival(BEFORE, True); a_plan = arrival(PLAN, True); a_both = arrival({**PLAN, 65: "crew24"}, True)
    R["scenarios"] = dict(before=dict(summary(a_before[0], a_before[2]), vs_today=compare(E, a_before[0])),
                          dec14=compare(a_before[0], E),
                          plan=dict(summary(a_plan[0], a_plan[2]), vs_today=compare(E, a_plan[0]), vs_before=compare(a_before[0], a_plan[0])),
                          keep_both=dict(summary(a_both[0], a_both[2]), vs_today=compare(E, a_both[0]), vs_plan=compare(a_plan[0], a_both[0])),
                          before_daytime=compare(D, arrival(BEFORE, False)[0]), plan_daytime=compare(D, arrival(PLAN, False)[0]))
    # which station would help most as the next 24/7 conversion, after West Bedford opens
    rank = []
    planned = {**TODAY, **PLAN}
    for s in ST:
        if planned[s["id"]] == "crew24":
            continue
        B = arrival({**PLAN, s["id"]: "crew24"}, True)[0]; c = compare(a_plan[0], B)
        rank.append(dict(id=s["id"], name=s["name"], staffing=planned[s["id"]], sooner=c["sooner"], avg=-c["sooner_avg"], minutes=-c["resident_minutes"],
                         new13=ppl((B <= 780) & (a_plan[0] > 780)), new8=ppl((B <= 480) & (a_plan[0] > 480))))
    R["next_station"] = sorted(rank, key=lambda x: -x["minutes"])
    # loss if a station closed (nights)
    loss = []
    for s in ST:
        if s["staffing"] != "planned":
            c = compare(E, arrival({s["id"]: "closed"}, True)[0]); loss.append(dict(id=s["id"], name=s["name"], later=c["later"], avg=c["later_avg"], minutes=c["resident_minutes"]))
    R["closures"] = sorted(loss, key=lambda x: -x["minutes"])

    # communities
    rows = []
    for c in sorted(set(com)):
        m = com == c; w = pop[m]
        if w.sum() < 50:
            continue
        av = lambda x: round(float((x[m] * w).sum() / w.sum() / 60), 1)
        rows.append(dict(name=c, pop=int(round(w.sum())), s65=round(100 * pop65[m].sum() / w.sum(), 1), day=av(D), night=av(E), plan=av(a_plan[0]),
                         over13=int(round(pop[m & (E > 780)].sum())), over17=int(round(pop[m & (E > 1050)].sum())), urban=int(pop[m & urban].sum() > w.sum() / 2),
                         first=ID[int(np.bincount(ke[m], w).argmax())], at=APP["meta"]["labels"][c]))
    R["communities"] = rows
    big = [r for r in rows if r["pop"] >= 500]
    R["worst_night"] = [[r["name"], r["night"], r["pop"]] for r in sorted(big, key=lambda r: -r["night"])[:10]]

    # emergency departments
    ed = APP["eds"]; inf, dart, cob, oth = (np.array(J[k]) for k in ("inf", "dart", "cob", "oth"))
    def nearest(night, st="open"):
        d = lambda k: np.array(J[f"{k}_{st}"]) if st != "open" else 0
        X = np.array([inf + d("inf"), dart + d("dart"), (cob + d("cob")) if not night else np.full(N, 10**6), oth])
        return X.min(0), X.argmin(0)
    d0, k0 = nearest(False); d1, k1 = nearest(True); ch = (d1 - d0) >= 60
    sac = k0 == 2
    R["ed"] = dict(within15_day=share(d0 <= 900), within15_night=share(d1 <= 900), within30_day=share(d0 <= 1800), within30_night=share(d1 <= 1800),
                   over30_day=ppl(d0 > 1800), over30_night=ppl(d1 > 1800), median_day=round(wq(d0, pop, .5) / 60, 1), median_night=round(wq(d1, pop, .5) / 60, 1),
                   cobequid_nearest=ppl(sac), cobequid_day=round(float((d0 * pop)[sac].sum() / pop[sac].sum() / 60), 1), cobequid_night=round(float((d1 * pop)[sac].sum() / pop[sac].sum() / 60), 1),
                   longer_overnight=ppl(ch), longer_avg=round(float(((d1 - d0) * pop)[ch].sum() / pop[ch].sum() / 60), 1),
                   where=[[c, int(round(v))] for c, v in pd.Series(pop[ch]).groupby(com[ch]).sum().sort_values(ascending=False).head(6).items()])
    dm = com == "Dartmouth"
    east = np.isin(com, ["Dartmouth", "Cole Harbour", "Eastern Passage", "Shearwater", "Westphal", "Cow Bay", "Cherry Brook", "North Preston", "East Preston", "Lake Loon"])
    av = lambda x, m: round(float((x * pop)[m].sum() / pop[m].sum() / 60), 1)
    R["qeii"] = dict(dartmouth_pop=ppl(dm), east_pop=ppl(east), within15=share(inf <= 900), over30=ppl(inf > 1800),
                     **{k: dict(dartmouth=av(inf + (np.array(J[f"inf_{k}"]) if k != "open" else 0), dm), east=av(inf + (np.array(J[f"inf_{k}"]) if k != "open" else 0), east),
                                delayed5=ppl(np.array(J[f"inf_{k}"]) >= 300) if k != "open" else 0) for k in ("open", "macdonald", "mackay", "both")})

    # ---------- checks against independent HRFE figures, address level
    P = pd.read_pickle(INT / "points.pkl"); z = np.load(INT / "address_times.npz"); T = z["T"][:-1]; w = P["pop"].values
    prime = pd.to_numeric(P.prime, errors="coerce").values; ids = np.array(ID[:-1]); use = np.load(INT / "hex_full.npz")["use"]
    k = use & ~np.isnan(prime); mine = ids[T.argmin(0)]
    pos = {s: i for i, s in enumerate(ids)}; pi = np.array([pos.get(int(x), -1) if x == x else -1 for x in prime]); q = k & (pi >= 0)
    gap = T[pi[q], np.nonzero(q)[0]] - T[:, q].min(0)
    u = P.urban.values == 1; tm = T.min(0)
    R["checks"] = dict(prime_match=round(100 * float(w[k & (mine == prime)].sum() / w[k].sum()), 1), prime_within_60s=round(100 * float((w[q] * (gap <= 60)).sum() / w[q].sum()), 1),
                       model_p90_urban=round(wq(tm[use & u], w[use & u], .9)), model_p90_rural=round(wq(tm[use & ~u], w[use & ~u], .9)), hrfe_p90_urban=361, hrfe_p90_rural=695)
    def addr(night, f=1.0):
        A = DISPATCH + np.array([turnout(TODAY[i], night) for i in ids])[:, None] + T * f
        return A.min(0)
    R["address_level"] = dict(day=[round(100 * float(w[use & (addr(False) <= b)].sum() / w[use].sum()), 1) for b in BANDS],
                              night=[round(100 * float(w[use & (addr(True) <= b)].sum() / w[use].sum()), 1) for b in BANDS])
    # sensitivity: all running speeds 15 % slower / faster
    R["sensitivity"] = {}
    for nm, f in (("slower", 1 / .85), ("faster", 1 / 1.15)):
        TF = np.where(TT < 1e6, TT * f, TT); a, b = arrival(None, False, TF), arrival(None, True, TF); bef = arrival(BEFORE, True, TF)
        R["sensitivity"][nm] = dict(day=summary(a[0], a[2])["within"], night=summary(b[0], b[2])["within"], clock_later=compare(a[0], b[0])["later"], clock_avg=compare(a[0], b[0])["later_avg"],
                                    dec14_sooner=compare(bef[0], b[0])["sooner"], dec14_later=compare(bef[0], b[0])["later"], over13=ppl(b[0] > 780))
    R["over13_night"] = ppl(E > 780); R["over13_day"] = ppl(D > 780); R["over17_night"] = ppl(E > 1050)
    (OUT / "results.json").write_text(json.dumps(R, indent=1, ensure_ascii=False))
    show = {k: v for k, v in R.items() if k not in ("communities", "next_station", "closures")}
    print(json.dumps(show, indent=0, ensure_ascii=False).replace("\n", " "))
    print(pd.DataFrame(R["next_station"]).head(12).to_string()); print(pd.DataFrame(R["closures"]).head(8).to_string())


if __name__ == "__main__":
    main()
