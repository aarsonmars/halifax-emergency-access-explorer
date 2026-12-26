/* Pure calculations: no DOM, no map. Shared by the page and the Node tests. */
const Model = (() => {
  const R = 6378137, OFF = 1e6;
  let H, APP, G, n, S, T, idx;

  function init(hexes, app, graph) {
    H = hexes; APP = app; S = app.stations; n = H.pop.length;
    // Station -> hexagon travel seconds, dense for speed.
    T = S.map(() => new Float64Array(n).fill(OFF));
    H.st.forEach((row, h) => { for (let i = 0; i < row.length; i += 2) T[row[i]][h] = row[i + 1]; });
    idx = new Map(); for (let h = 0; h < n; h++) idx.set(H.q[h] + "," + H.r[h], h);
    H.x = new Float64Array(n); H.y = new Float64Array(n);
    for (let h = 0; h < n; h++) {
      H.x[h] = H.size * Math.sqrt(3) * (H.q[h] + H.r[h] / 2);
      H.y[h] = H.size * 1.5 * H.r[h];
    }
    if (graph) loadGraph(graph);
    return { n, stations: S };
  }

  const lonLat = (x, y) => [x / R * 180 / Math.PI, (2 * Math.atan(Math.exp(y / R)) - Math.PI / 2) * 180 / Math.PI];
  const project = (lon, lat) => [lon * Math.PI / 180 * R, Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)) * R];
  const centre = (h) => lonLat(H.x[h], H.y[h]);

  function hexAt(lon, lat, maxMetres = 1200) {
    const [X, Y] = project(lon, lat);
    const q = (Math.sqrt(3) / 3 * X - Y / 3) / H.size, r = (2 / 3 * Y) / H.size, s = -q - r;
    let rq = Math.round(q), rr = Math.round(r); const rs = Math.round(s);
    const dq = Math.abs(rq - q), dr = Math.abs(rr - r), ds = Math.abs(rs - s);
    if (dq > dr && dq > ds) rq = -rr - rs; else if (dr > ds) rr = -rq - rs;
    const hit = idx.get(rq + "," + rr);
    if (hit !== undefined) return hit;
    const k = Math.cos(lat * Math.PI / 180); let best = -1, bd = maxMetres / k;
    for (let h = 0; h < n; h++) { const d = Math.hypot(H.x[h] - X, H.y[h] - Y); if (d < bd) { bd = d; best = h; } }
    return best;
  }

  /* ---- first crew ---- */
  function turnout(model, night) {
    const m = APP.meta;
    if (model === "closed" || model === "planned") return OFF;
    if (model === "crew24" || (model === "weekday" && !night)) return m.turnout_crew;
    return m.turnout_volunteer;
  }
  const staffing = (s, change) => (change && change[s.id]) || s.staffing;

  /* Alarm-to-arrival seconds for every hexagon. `site` is an optional trial station with a 24/7 crew. */
  function arrival(change, night, site) {
    const A = new Float64Array(n).fill(Infinity), k = new Int16Array(n), crew = new Uint8Array(n);
    S.forEach((s, i) => {
      const to = turnout(staffing(s, change), night); if (to >= OFF) return;
      const t = T[i], add = APP.meta.dispatch + to, c = to === APP.meta.turnout_crew ? 1 : 0;
      for (let h = 0; h < n; h++) { const v = add + t[h]; if (v < A[h]) { A[h] = v; k[h] = i; crew[h] = c; } }
    });
    if (site) {
      const add = APP.meta.dispatch + APP.meta.turnout_crew;
      for (let h = 0; h < n; h++) { const v = add + site.times[h]; if (v < A[h]) { A[h] = v; k[h] = -1; crew[h] = 1; } }
    }
    return { A, k, crew };
  }

  const people = (test) => { let p = 0; for (let h = 0; h < n; h++) if (test(h)) p += H.pop[h]; return p; };
  function quantile(v, q, test = () => true) {
    const o = []; let tot = 0;
    for (let h = 0; h < n; h++) if (test(h)) { o.push(h); tot += H.pop[h]; }
    o.sort((a, b) => v[a] - v[b]); let c = 0;
    for (const h of o) { c += H.pop[h]; if (c >= q * tot) return v[h]; }
    return NaN;
  }
  function summary({ A, crew }) {
    const total = people(() => true), b = APP.meta.bands;
    const target = (h) => H.urban[h] ? b[0] : crew[h] ? b[1] : b[2];
    return {
      total, within: b.map((x) => people((h) => A[h] <= x)), crewFirst: people((h) => crew[h]),
      meets: people((h) => A[h] <= target(h)), median: quantile(A, .5), p90: quantile(A, .9),
    };
  }
  function compare(A, B, by = 60) {
    const r = { sooner: 0, later: 0, soonerSum: 0, laterSum: 0, minutes: 0, soonerWhere: {}, laterWhere: {} };
    for (let h = 0; h < n; h++) {
      const d = B[h] - A[h], p = H.pop[h], c = H.communities[H.com[h]]; r.minutes += d * p / 60;
      if (d <= -by) { r.sooner += p; r.soonerSum += d * p; r.soonerWhere[c] = (r.soonerWhere[c] || 0) + p; }
      if (d >= by) { r.later += p; r.laterSum += d * p; r.laterWhere[c] = (r.laterWhere[c] || 0) + p; }
    }
    const top = (o) => Object.entries(o).sort((x, y) => y[1] - x[1]);
    return {
      sooner: r.sooner, later: r.later, minutes: r.minutes,
      soonerAvg: r.sooner ? -r.soonerSum / r.sooner / 60 : 0, laterAvg: r.later ? r.laterSum / r.later / 60 : 0,
      soonerWhere: top(r.soonerWhere), laterWhere: top(r.laterWhere),
    };
  }

  /* ---- emergency departments (general traffic) ---- */
  function emergency(late, bridge = "open") {
    const d = (k) => bridge === "open" ? null : H[k + "_" + bridge];
    const di = d("inf"), dd = d("dart"), dc = d("cob");
    const t = new Float64Array(n), k = new Int8Array(n), inf = new Float64Array(n);
    for (let h = 0; h < n; h++) {
      inf[h] = H.inf[h] + (di ? di[h] : 0);
      let v = inf[h], j = 0; const x = H.dart[h] + (dd ? dd[h] : 0); if (x < v) { v = x; j = 1; }
      if (!late) { const c = H.cob[h] + (dc ? dc[h] : 0); if (c < v) { v = c; j = 2; } }
      if (H.oth[h] < v) { v = H.oth[h]; j = H.othId[h]; }
      t[h] = v; k[h] = j;
    }
    return { t, k, inf };
  }

  /* ---- shortest paths on the shipped road graph (trial stations) ---- */
  function loadGraph(g) {
    const N = g.x.length, m = g.b.length; let a = 0;
    const head = new Int32Array(N + 1), A = new Int32Array(m);
    for (let i = 0; i < m; i++) { a += g.dA[i]; A[i] = a; head[a + 1]++; }
    for (let i = 0; i < N; i++) head[i + 1] += head[i];
    G = { ...g, N, head, to: Int32Array.from(g.b), w: Int32Array.from(g.ds) };
  }
  function nearestNode(lon, lat) {
    const x = (lon - G.lon0) * 1e4, y = (lat - G.lat0) * 1e4, k = Math.cos(lat * Math.PI / 180);
    let best = -1, bd = Infinity;
    for (let i = 0; i < G.N; i++) {
      if (G.head[i] === G.head[i + 1]) continue;
      const d = ((G.x[i] - x) * k) ** 2 + (G.y[i] - y) ** 2; if (d < bd) { bd = d; best = i; }
    }
    return { node: best, lon: G.x[best] / 1e4 + G.lon0, lat: G.y[best] / 1e4 + G.lat0, metres: Math.sqrt(bd) * 11.12 };
  }
  function searchFrom(node) {
    const D = new Float64Array(G.N).fill(Infinity), heap = [[0, node]]; D[node] = 0;
    const push = (e) => { let i = heap.push(e) - 1; while (i) { const p = (i - 1) >> 1; if (heap[p][0] <= heap[i][0]) break; [heap[p], heap[i]] = [heap[i], heap[p]]; i = p; } };
    const pop = () => {
      const top = heap[0], last = heap.pop();
      if (heap.length) { heap[0] = last; let i = 0; for (;;) { let c = 2 * i + 1; if (c >= heap.length) break; if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++; if (heap[i][0] <= heap[c][0]) break; [heap[c], heap[i]] = [heap[i], heap[c]]; i = c; } }
      return top;
    };
    while (heap.length) {
      const [d, u] = pop(); if (d > D[u]) continue;
      for (let e = G.head[u]; e < G.head[u + 1]; e++) { const v = G.to[e], x = d + G.w[e]; if (x < D[v]) { D[v] = x; push([x, v]); } }
    }
    const t = new Float64Array(n);
    for (let h = 0; h < n; h++) {
      const a = G.ha[h] >= 0 ? D[G.ha[h]] + G.sa[h] : Infinity, b = G.hb[h] >= 0 ? D[G.hb[h]] + G.sb[h] : Infinity;
      t[h] = Math.min(a, b) / 10;
    }
    return t;
  }

  return {
    init, arrival, summary, compare, emergency, hexAt, centre, project, nearestNode, searchFrom, people, quantile, staffing, turnout,
    get hexes() { return H; }, get travel() { return T; }, get n() { return n; },
  };
})();
if (typeof module !== "undefined") module.exports = Model;
