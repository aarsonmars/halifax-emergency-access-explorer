/* Runs the page's own model in Node and compares it with src/results.py. */
const fs = require("fs"), path = require("path");
const M = require("../js/model.js"), D = path.join(__dirname, "../data/processed/");
const rd = (f) => JSON.parse(fs.readFileSync(D + f, "utf8"));
const app = rd("app.json"), res = rd("results.json"); M.init(rd("hexes.json"), app, rd("graph.json"));
let bad = 0, n = 0;
const ok = (name, a, b, tol) => { n++; const pass = Math.abs(a - b) <= tol; if (!pass) bad++; console.log(`${pass ? "PASS" : "FAIL"}  ${name}: page ${(+a).toFixed(1)} | python ${b}`); };
const BEFORE = { 50: "weekday", 65: "crew24" }, PLAN = { 1: "crew24" }, KEEP = { ...PLAN, 65: "crew24" };
const day = M.arrival(null, false), night = M.arrival(null, true);
for (const [k, r, p] of [["day", day, res.day], ["night", night, res.night], ["before", M.arrival(BEFORE, true), res.scenarios.before], ["plan", M.arrival(PLAN, true), res.scenarios.plan], ["keep both", M.arrival(KEEP, true), res.scenarios.keep_both]]) {
  const s = M.summary(r);
  s.within.forEach((v, i) => ok(`${k}: people within band ${i + 1}`, v, p.people_within[i], 1));
  ok(`${k}: crew first`, s.crewFirst, p.crew_first_people, 1); ok(`${k}: meets area target %`, 100 * s.meets / s.total, p.meets_area_target, .06);
  ok(`${k}: median min`, s.median / 60, p.median, .06);
}
const c = M.compare(day.A, night.A); ok("after hours: later", c.later, res.clock.later, 1); ok("after hours: average", c.laterAvg, res.clock.later_avg, .06);
for (const [k, ch] of [["before", BEFORE], ["plan", PLAN]]) { const x = M.compare(night.A, M.arrival(ch, true).A), p = res.scenarios[k].vs_today; ok(`${k}: sooner`, x.sooner, p.sooner, 1); ok(`${k}: later`, x.later, p.later, 1); }
for (const r of res.next_station.slice(0, 5)) { const x = M.compare(M.arrival(PLAN, true).A, M.arrival({ ...PLAN, [r.id]: "crew24" }, true).A); ok(`next station ${r.id}: resident-minutes`, -x.minutes, r.minutes, 1); }
const e0 = M.emergency(false), e1 = M.emergency(true), ec = M.compare(e0.t, e1.t); ok("ER after midnight: longer", ec.later, res.ed.longer_overnight, 1); ok("ER after midnight: average", ec.laterAvg, res.ed.longer_avg, .06);
const dm = M.hexes.communities.indexOf("Dartmouth");
for (const b of ["open", "macdonald", "mackay", "both"]) { const { inf } = M.emergency(false, b); let s = 0, w = 0; for (let h = 0; h < M.n; h++) if (M.hexes.com[h] === dm) { s += inf[h] * M.hexes.pop[h]; w += M.hexes.pop[h]; } ok(`Dartmouth to QEII, ${b}`, s / w / 60, res.qeii[b].dartmouth, .06); }
// Trial-station search: place it at existing stations and compare with the full-network result.
const errs = []; let t0 = Date.now();
app.stations.forEach((s, i) => { const nn = M.nearestNode(s.lon, s.lat), t = M.searchFrom(nn.node); for (let h = 0; h < M.n; h++) if (M.travel[i][h] < 900) errs.push([Math.abs(t[h] - M.travel[i][h]), M.hexes.pop[h]]); });
errs.sort((a, b) => a[0] - b[0]); const W = errs.reduce((a, e) => a + e[1], 0); let q = 0; const at = {}; for (const [d, w] of errs) { q += w; for (const p of [.5, .9]) if (!(p in at) && q >= p * W) at[p] = d; }
console.log(`trial-station search vs full network: median difference ${at[.5].toFixed(0)} s, 90th percentile ${at[.9].toFixed(0)} s, ${((Date.now() - t0) / app.stations.length).toFixed(0)} ms per search`);
n++; if (at[.9] > 45) { bad++; console.log("FAIL  trial-station search too coarse"); }
console.log(`${n - bad}/${n} passed`); process.exit(bad ? 1 : 0);
