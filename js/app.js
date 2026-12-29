/* Page behaviour. All numbers come from js/model.js or data/processed/results.json. */
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const nf = new Intl.NumberFormat("en-CA");
const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const TIMES = {
  day: { label: "weekday daytime", night: false, late: false },
  eve: { label: "evenings and weekends", night: true, late: false },
  late: { label: "midnight to 7 a.m.", night: true, late: true },
};
const PRESETS = {
  today: { label: "Modelled staffing baseline (Dec. 14, 2026)", change: {} },
  before: { label: "Before 14 December: Station 65 had the 24/7 crew", change: { 50: "weekday", 65: "crew24" } },
  plan: { label: "West Bedford Station 1 opens (expected Feb–Mar 2027)", change: { 1: "crew24" } },
  keep: { label: "West Bedford opens and Station 65 gets its 24/7 crew back", change: { 65: "crew24", 1: "crew24" } },
};
const MODELS = { crew24: "Crew in the station 24/7", weekday: "Crew weekdays 7:00–5:30, volunteers otherwise", volunteer: "Volunteers only", closed: "Closed", planned: "Not open yet" };
const BAND = ["#2dd4bf", "#fde047", "#fb923c", "#e11d48"];
const DRIVE = { cuts: [600, 1200, 1800, 2700], colors: ["#2b4a78", "#3f74b5", "#6aa5e0", "#a9cdf3", "#edf5fe"], labels: ["Under 10 min", "10–20", "20–30", "30–45", "Over 45 min"] };
const ADDED = { cuts: [30, 120, 240], colors: ["#475569", "#a16207", "#eab308", "#fef08a"], labels: ["No real change", "0.5–2 min longer", "2–4", "More than 4 min"] };
const CHANGE = { cuts: [-120, -60, 60, 120], colors: ["#38bdf8", "#2b7fae", "#475569", "#b9682d", "#fb923c"], labels: ["More than 2 min sooner", "1–2 min sooner", "Within 1 min", "1–2 min later", "More than 2 min later"] };

const state = { time: "day", view: "crew", bridge: "open", preset: "today", change: {}, site: null, placing: false, sel: null, sort: ["night", -1], allRows: false };
let app, res, H, hexLayer, map, stationLayer, siteMarker, cur = {};
const markers = {};

/* ---------- words and numbers ---------- */
const min1 = (s) => (s / 60).toFixed(1);
const near = (v) => { const r = v >= 10000 ? Math.round(v / 100) * 100 : v >= 1000 ? Math.round(v / 50) * 50 : v >= 100 ? Math.round(v / 10) * 10 : Math.round(v); return nf.format(r); };
const pct = (a, b) => Math.round(100 * a / b) + "%";
const bucket = (v, cuts) => { let i = 0; while (i < cuts.length && v > cuts[i]) i++; return i; };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const stationById = (id) => app.stations.find((s) => s.id === +id);
const active = () => state.preset !== "today" || !!state.site;
const listTop = (w, k = 3) => w.slice(0, k).map(([c, v]) => `${esc(c)} (${near(v)})`).join(", ");
const modelOf = (s) => Model.staffing(s, state.change);

/* ---------- hexagon canvas ---------- */
const HexLayer = L.Layer.extend({
  onAdd(m) {
    this._map = m; this._c = L.DomUtil.create("canvas", "leaflet-zoom-animated"); this._c.style.pointerEvents = "none";
    m.getPane("hex").appendChild(this._c);
    m.on("moveend resize", this.draw, this); m.on("zoomanim", this._anim, this); this.draw();
  },
  onRemove(m) { this._c.remove(); m.off("moveend resize", this.draw, this); m.off("zoomanim", this._anim, this); },
  _anim(e) {
    const m = this._map, scale = m.getZoomScale(e.zoom, this._zoom), half = m.getSize().multiplyBy(.5 + this._pad);
    const tl = half.multiplyBy(-scale).add(m.project(this._centre, e.zoom)).subtract(m._getNewPixelOrigin(e.center, e.zoom));
    L.DomUtil.setTransform(this._c, tl, scale);
  },
  draw() {
    const m = this._map; if (!m || !cur.color) return;
    this._pad = .25; this._zoom = m.getZoom(); this._centre = m.getCenter();
    const size = m.getSize(), pad = size.multiplyBy(this._pad).round(), dpr = Math.min(2, window.devicePixelRatio || 1);
    const W = size.x + 2 * pad.x, HH = size.y + 2 * pad.y, c = this._c, g = c.getContext("2d");
    c.width = W * dpr; c.height = HH * dpr; c.style.width = W + "px"; c.style.height = HH + "px";
    L.DomUtil.setTransform(c, m.containerPointToLayerPoint([-pad.x, -pad.y]), 1);
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const world = 256 * 2 ** this._zoom, k = world / (2 * Math.PI * 6378137), o = m.project(this._centre), ox = o.x - W / 2, oy = o.y - HH / 2;
    const real = H.size * k, r = Math.max(real * .965, 1.7), dx = r * Math.sqrt(3) / 2;
    const groups = {};
    for (let h = 0; h < Model.n; h++) {
      const x = H.x[h] * k + world / 2 - ox, y = world / 2 - H.y[h] * k - oy;
      if (x < -r || y < -r || x > W + r || y > HH + r) continue;
      const key = cur.color[h] + (cur.dim && !cur.dim(h) ? "|d" : ""); (groups[key] ||= []).push(x, y, h);
    }
    const path = (x, y) => { g.moveTo(x, y - r); g.lineTo(x + dx, y - r / 2); g.lineTo(x + dx, y + r / 2); g.lineTo(x, y + r); g.lineTo(x - dx, y + r / 2); g.lineTo(x - dx, y - r / 2); g.closePath(); };
    for (const [key, a] of Object.entries(groups)) {
      const [col, d] = key.split("|"); g.globalAlpha = d ? .16 : col === "#475569" ? .5 : .82; g.fillStyle = col; g.beginPath();
      for (let i = 0; i < a.length; i += 3) path(a[i], a[i + 1]); g.fill();
    }
    g.globalAlpha = 1;
    if ($("#show-older").checked && real > 3) {
      g.strokeStyle = "#ffffff"; g.lineWidth = 1.1; g.beginPath();
      for (const a of Object.values(groups)) for (let i = 0; i < a.length; i += 3) if (H.pop65[a[i + 2]] / H.pop[a[i + 2]] >= .25) path(a[i], a[i + 1]);
      g.stroke();
    }
    if (state.sel?.hex >= 0) {
      const h = state.sel.hex, x = H.x[h] * k + world / 2 - ox, y = world / 2 - H.y[h] * k - oy, big = Math.max(r, 7) / r;
      g.beginPath(); for (let i = 0; i < 6; i++) { const a = Math.PI / 3 * i - Math.PI / 2; g.lineTo(x + Math.cos(a) * r * big, y + Math.sin(a) * r * big); } g.closePath();
      g.lineWidth = 5; g.strokeStyle = "#0b0f16"; g.stroke(); g.lineWidth = 2.5; g.strokeStyle = "#fff"; g.stroke();
    }
  },
});

/* ---------- state to map ---------- */
function compute() {
  const t = TIMES[state.time];
  cur = { time: t };
  cur.now = Model.arrival(state.change, t.night, state.site);
  cur.today = active() ? Model.arrival(null, t.night) : cur.now;
  cur.day = Model.arrival(state.change, false, state.site);
  cur.night = Model.arrival(state.change, true, state.site);
  cur.er = Model.emergency(t.late, state.view === "qeii" ? state.bridge : "open");
  const n = Model.n; cur.color = new Array(n);
  const paint = (f) => { for (let h = 0; h < n; h++) cur.color[h] = f(h); };
  if (state.view === "crew") paint((h) => BAND[bucket(cur.now.A[h], app.meta.bands)]);
  if (state.view === "added") paint((h) => ADDED.colors[bucket(cur.night.A[h] - cur.day.A[h], ADDED.cuts)]);
  if (state.view === "change") paint((h) => { const d = cur.now.A[h] - cur.today.A[h]; return CHANGE.colors[d <= -120 ? 0 : d <= -60 ? 1 : d < 60 ? 2 : d < 120 ? 3 : 4]; });
  if (state.view === "er") paint((h) => DRIVE.colors[bucket(cur.er.t[h], DRIVE.cuts)]);
  if (state.view === "qeii") paint((h) => DRIVE.colors[bucket(cur.er.inf[h], DRIVE.cuts)]);
  if (state.sel?.type === "station" && state.view === "crew") {
    const i = app.stations.findIndex((s) => s.id === state.sel.id); cur.dim = (h) => cur.now.k[h] === i;
  }
}

function render() {
  compute(); hexLayer.draw(); drawMarkers(); drawLegend(); drawPlace(); drawLab();
  for (const [attr, v] of [["time", state.time], ["view", state.view], ["bridge", state.bridge]]) $$(`[data-${attr}]`).forEach((b) => b.setAttribute("aria-pressed", b.dataset[attr] === v));
  $("#bridge-group").hidden = state.view !== "qeii";
  const p = new URLSearchParams(); if (state.time !== "day") p.set("time", state.time); if (state.view !== "crew") p.set("view", state.view);
  if (state.view === "qeii" && state.bridge !== "open") p.set("bridge", state.bridge); if (PRESETS[state.preset] && state.preset !== "today") p.set("test", state.preset);
  history.replaceState(null, "", p.size ? "#" + p : location.pathname + location.search);
}

const sw = (c, t) => `<span><i class="sw" style="background:${c}"></i>${t}</span>`;
const shapes = {
  crew: '<circle cx="9" cy="9" r="6.2" fill="#fff" stroke="#0b0f16" stroke-width="1.6"/>',
  half: '<circle cx="9" cy="9" r="6.2" fill="#0b0f16" stroke="#fff" stroke-width="1.8"/><path d="M9 2.8a6.2 6.2 0 0 0 0 12.4z" fill="#fff"/>',
  vol: '<circle cx="9" cy="9" r="5.8" fill="#0b0f16" stroke="#fff" stroke-width="2"/>',
  closed: '<path d="M4 4l10 10M14 4L4 14" stroke="#fff" stroke-width="2.4"/>',
  er: '<rect x="1.5" y="1.5" width="15" height="15" rx="3.5" fill="#fff" stroke="#0b0f16" stroke-width="1.4"/><path d="M6 5v8M12 5v8M6 9h6" stroke="#b91c1c" stroke-width="2"/>',
};
const svg = (k, s = 18) => `<svg viewBox="0 0 18 18" width="${s}" height="${s}" aria-hidden="true">${shapes[k]}</svg>`;
const shapeOf = (m) => ({ crew24: "crew", weekday: "half", volunteer: "vol", closed: "closed", planned: "closed" }[m]);

function drawLegend() {
  const v = state.view; let a = "";
  if (v === "crew") a = `<strong>Minutes from 911 call to first crew, ${cur.time.label}</strong>` + ["Within 8", "8 to 13", "13 to 17.5", "Over 17.5"].map((t, i) => sw(BAND[i], t)).join("");
  if (v === "added") a = "<strong>Extra wait on nights and weekends compared with weekday daytime</strong>" + ADDED.labels.map((t, i) => sw(ADDED.colors[i], t)).join("");
  if (v === "change") a = `<strong>Change from the modelled baseline, ${cur.time.label}</strong>` + CHANGE.labels.map((t, i) => sw(CHANGE.colors[i], t)).join("");
  if (v === "er") a = `<strong>Drive to the nearest open emergency department, ${cur.time.label}</strong>` + DRIVE.labels.map((t, i) => sw(DRIVE.colors[i], t)).join("");
  if (v === "qeii") a = "<strong>Drive to the QEII Halifax Infirmary</strong>" + DRIVE.labels.map((t, i) => sw(DRIVE.colors[i], t)).join("");
  const m = ["er", "qeii"].includes(v) ? `<span>${svg("er", 15)}Emergency department</span>`
    : `<span>${svg("crew", 15)}Crew 24/7</span><span>${svg("half", 15)}Crew on weekdays only</span><span>${svg("vol", 15)}Volunteers</span>`;
  $("#legend").innerHTML = a + '<i class="break"></i>' + m + `<span>Only places with residents are coloured.</span>`;
}

function drawMarkers() {
  stationLayer.clearLayers(); if (!$("#show-stations").checked) return;
  const hosp = ["er", "qeii"].includes(state.view);
  if (hosp) {
    app.eds.forEach((e, j) => {
      const open = !cur.time.late || e.open[1] - e.open[0] === 24; if (state.view === "qeii" && j) return;
      const mk = L.marker([e.lat, e.lon], { icon: L.divIcon({ className: "st-icon" + (open ? "" : " off"), html: svg("er", 22), iconSize: [22, 22] }), title: e.name, alt: e.name, keyboard: false });
      mk.bindTooltip(`<b>${esc(e.name)}</b><br>${e.open[1] - e.open[0] === 24 ? "Open 24 hours" : "Open 7 a.m. to midnight"}${open ? "" : " (closed now)"}`, { direction: "top", offset: [0, -8] }).addTo(stationLayer);
    });
    return;
  }
  app.stations.forEach((s) => {
    const m = modelOf(s); if (m === "planned") return;
    const on = state.sel?.type === "station" && state.sel.id === s.id, z = on ? 28 : map.getZoom() < 9 ? 9 : map.getZoom() < 11 ? 13 : 19;
    const mk = L.marker([s.lat, s.lon], { icon: L.divIcon({ className: "st-icon", html: svg(shapeOf(m), z), iconSize: [z, z] }), alt: `Station ${s.id}, ${s.name}`, zIndexOffset: m === "crew24" ? 200 : 0 });
    mk.bindTooltip(`<b>Station ${s.id}, ${esc(s.name)}</b><br>${MODELS[m]}`, { direction: "top", offset: [0, -8] });
    mk.on("click keypress", (e) => { if (e.type === "keypress" && e.originalEvent.key !== "Enter") return; L.DomEvent.stop(e); selectStation(s.id); });
    mk.addTo(stationLayer); markers[s.id] = mk;
  });
}

/* ---------- detail panel ---------- */
function arrivalBars(rows) {
  const max = Math.max(1200, ...rows.map((r) => r.total));
  const w = (s) => (100 * s / max).toFixed(2) + "%";
  return rows.map((r) => `<div class="arrive"><div class="row"><span>${r.label}</span><b>${min1(r.total)} min</b></div>
    <div class="track" role="img" aria-label="${r.label}: call handling ${min1(r.d)}, leaving the station ${min1(r.t)}, driving ${min1(r.v)} minutes">
    <span class="seg-d" style="width:${w(r.d)}"></span><span class="seg-t" style="width:${w(r.t)}"></span><span class="seg-v" style="width:${w(r.v)}"></span></div></div>`).join("")
    + `<div class="key"><span><i style="background:#64748b"></i>Call handling</span><span><i style="background:#a78bfa"></i>Leaving the station</span><span><i style="background:#e2e8f0"></i>Driving</span></div>`;
}
const who = (k) => k < 0 ? "Trial station" : `Station ${app.stations[k].id}, ${esc(app.stations[k].name)}`;
function parts(r, h) { const t = r.crew[h] ? app.meta.turnout_crew : app.meta.turnout_volunteer; return { total: r.A[h], d: app.meta.dispatch, t, v: r.A[h] - app.meta.dispatch - t }; }

function drawPlace() {
  const s = state.sel, el = $("#place");
  if (s?.type === "hex") {
    const h = s.hex, c = H.communities[H.com[h]], d = cur.day, n = cur.night, same = d.k[h] === n.k[h] && Math.abs(d.A[h] - n.A[h]) < 1;
    const urban = H.urban[h], er = Model.emergency(false), el8 = Model.emergency(true), name = (k) => esc(app.eds[k].short);
    const rows = same ? [{ label: "Any time", ...parts(d, h) }] : [{ label: "Weekday daytime", ...parts(d, h) }, { label: "Nights and weekends", ...parts(n, h) }];
    el.innerHTML = `<h2>${esc(c)}</h2><p>About ${near(Math.max(1, H.pop[h]))} residents live in this ${s.far ? "nearest populated " : ""}hexagon.</p>
      <h3>First fire crew</h3>${arrivalBars(rows)}
      <p>${same ? `${who(d.k[h])} arrives first, with ${d.crew[h] ? "a crew already in the station" : "volunteers who travel to the station first"}.`
        : d.k[h] === n.k[h] ? `${who(d.k[h])} arrives first at all hours. Its crew works weekdays, so volunteers respond the rest of the week.`
          : `${who(d.k[h])} arrives first on weekdays, ${who(n.k[h])} on nights and weekends.`}
      Council's target here is ${urban ? "8 minutes" : "13 minutes with a crew on duty, or 17.5 with volunteers"}.</p>
      <h3>Emergency department</h3>
      <div class="stat-grid"><div class="stat"><strong>${Math.round(er.t[h] / 60)} min</strong><span>to ${name(er.k[h])}, 7 a.m. to midnight</span></div>
      <div class="stat"><strong>${Math.round(el8.t[h] / 60)} min</strong><span>to ${name(el8.k[h])}, overnight</span></div></div>
      <button class="ghost" id="clear-sel">Back to the whole region</button>`;
  } else if (s?.type === "station") {
    const st = stationById(s.id), i = app.stations.indexOf(st), m = modelOf(st);
    const first = (r) => Model.people((h) => r.k[h] === i);
    el.innerHTML = `<h2>Station ${st.id}, ${esc(st.name)}</h2><p>${esc(st.address)}</p>
      ${active() && state.view === "change" ? outcome("h3") : `<div class="stat-grid"><div class="stat"><strong>${near(first(cur.day))}</strong><span>residents it reaches first, weekday daytime</span></div>
      <div class="stat"><strong>${near(first(cur.night))}</strong><span>residents it reaches first, nights and weekends</span></div></div>`}
      <label class="field" for="st-model">Test different staffing</label>
      <select id="st-model">${["crew24", "weekday", "volunteer", "closed"].map((x) => `<option value="${x}" ${x === m ? "selected" : ""}>${MODELS[x]}${x === st.staffing ? " (baseline)" : ""}</option>`).join("")}</select>
      <p class="small">Staffing source: ${esc(st.source)}.</p>
      <button class="ghost" id="clear-sel">Back to the whole region</button>`;
    $("#st-model").addEventListener("change", (e) => {
      const v = e.target.value; state.change = { ...state.change }; if (v === st.staffing) delete state.change[st.id]; else state.change[st.id] = v;
      state.preset = Object.keys(state.change).length ? "custom" : "today"; if (state.preset === "custom") { state.view = "change"; if (state.time === "day" && v !== "closed") state.time = "eve"; } render();
    });
  } else {
    const hosp = ["er", "qeii"].includes(state.view);
    if (hosp) {
      const v = state.view === "er" ? cur.er.t : cur.er.inf, tot = Model.people(() => true);
      const bridges = state.bridge === "both" ? "both bridges" : state.bridge === "mackay" ? "the MacKay" : "the Macdonald";
      el.innerHTML = `<h2>${state.view === "er" ? "Nearest open emergency department" : "Reaching the QEII"}</h2>
        <p>${state.view === "er" ? (cur.time.late ? "The Cobequid centre in Lower Sackville is closed from midnight to 7 a.m., so its patients go to Halifax or Dartmouth." : "HRM has four general emergency departments. Cobequid, in Lower Sackville, closes at midnight.") : `The Infirmary is the province's adult Level 1 trauma centre. ${state.bridge === "open" ? "Close a bridge above to see the detour." : `Shown with ${bridges} closed and no added congestion.`}`}</p>
        <div class="stat-grid"><div class="stat"><strong>${pct(Model.people((h) => v[h] <= 900), tot)}</strong><span>of residents within 15 minutes</span></div>
        <div class="stat"><strong>${near(Model.people((h) => v[h] > 1800))}</strong><span>residents more than 30 minutes away</span></div></div>
        <p class="small">Drives in general traffic without congestion. Select a place on the map for its own times.</p>`;
    } else if (state.view === "added") {
      const c = Model.compare(cur.day.A, cur.night.A);
      el.innerHTML = `<h2>What changes after hours</h2><p>Nights and weekends compared with weekday daytime${active() ? ", with your changes applied" : ""}.</p>
        <div class="stat-grid"><div class="stat later"><strong>${near(c.later)}</strong><span>residents wait at least a minute longer</span></div>
        <div class="stat"><strong>+${c.laterAvg.toFixed(1)} min</strong><span>average extra wait for them</span></div></div>
        <p><b>Most affected:</b> ${listTop(c.laterWhere, 5)}</p>`;
    } else if (active() && state.view === "change") {
      el.innerHTML = outcome();
    } else {
      const r = Model.summary(cur.now), t = r.total;
      el.innerHTML = `<h2>${state.time === "day" ? "Weekday daytime" : state.time === "eve" ? "Evenings and weekends" : "Midnight to 7 a.m."}</h2>
        <p>Select a place or a station on the map, or change the time of day.</p>
        <div class="stat-grid"><div class="stat"><strong>${pct(r.within[0], t)}</strong><span>of residents reached within 8 minutes of the call</span></div>
        <div class="stat"><strong>${near(t - r.within[1])}</strong><span>residents wait more than 13 minutes</span></div>
        <div class="stat"><strong>${pct(r.crewFirst, t)}</strong><span>get a crew that was already in the station</span></div>
        <div class="stat"><strong>${min1(r.median)} min</strong><span>typical wait (median resident)</span></div></div>`;
    }
  }
  $("#clear-sel")?.addEventListener("click", () => { state.sel = null; render(); flyHome(); });
}

function outcome(tag = "h2") {
  const c = Model.compare(cur.today.A, cur.now.A), when = cur.time.label;
  if (c.sooner < 50 && c.later < 50) return `<${tag}>No real change on ${when}</${tag}><p>${state.time === "day" && state.preset === "before" ? "Both stations have a crew on weekdays either way, so the 14 December change only shows on nights and weekends." : "Nobody's modelled wait changes by a minute or more."}</p>`;
  return `<${tag}>Effect on ${when}</${tag}><p>Compared with the modelled baseline, counting changes of a minute or more.</p>
    <div class="stat-grid"><div class="stat sooner"><strong>${near(c.sooner)}</strong><span>residents reached sooner${c.sooner ? `, by ${c.soonerAvg.toFixed(1)} min on average` : ""}</span></div>
    <div class="stat later"><strong>${near(c.later)}</strong><span>residents reached later${c.later ? `, by ${c.laterAvg.toFixed(1)} min on average` : ""}</span></div></div>
    ${c.sooner >= 50 ? `<p><b>Sooner:</b> ${listTop(c.soonerWhere)}</p>` : ""}${c.later >= 50 ? `<p><b>Later:</b> ${listTop(c.laterWhere)}</p>` : ""}`;
}

function drawLab() {
  $("#lab").innerHTML = `<h2>Test a decision</h2>
    <div class="presets" role="group" aria-label="Staffing scenarios">${Object.entries(PRESETS).map(([k, p]) => `<button class="preset" data-preset="${k}" aria-pressed="${state.preset === k}">${p.label}</button>`).join("")}</div>
    <div class="lab-actions"><button class="ghost ${state.placing ? "armed" : ""}" id="place-site" aria-pressed="${state.placing}">${state.placing ? "Now select a spot on the map" : state.site ? "Move the trial station" : "Place a trial 24/7 station"}</button>
    ${active() ? '<button class="ghost" id="reset-lab">Reset</button>' : ""}</div>
    ${state.preset === "custom" ? `<p class="small"><b>Testing:</b> ${describe()}</p>` : ""}${state.site ? `<p class="small">The trial station sits at the nearest road junction in ${esc(state.site.where)}. Drive times follow the road network.</p>` : ""}`;
  $$("[data-preset]").forEach((b) => b.addEventListener("click", () => setPreset(b.dataset.preset)));
  $("#place-site").addEventListener("click", () => { state.placing = !state.placing; map.getContainer().style.cursor = state.placing ? "crosshair" : ""; drawLab(); $("#place-site").focus(); });
  $("#reset-lab")?.addEventListener("click", () => { state.site = null; siteMarker?.remove(); siteMarker = null; setPreset("today"); });
}
function describe() {
  return Object.entries(state.change).map(([id, m]) => `Station ${id}: ${MODELS[m].toLowerCase()}`).join("; ") + ".";
}

/* ---------- actions ---------- */
const fly = (ll, z) => map.setView(ll, z, { animate: !calm });
const HOME = [[44.42, -64.1], [45.3, -62.13]]; // whole populated region, east and north included
const flyHome = () => map.fitBounds(HOME, { padding: [8, 8], animate: !calm });
function setPreset(k) {
  state.preset = k; state.change = { ...PRESETS[k].change };
  if (k === "today" && !state.site) { if (state.view === "change") state.view = "crew"; }
  else { state.view = "change"; if (state.time === "day") state.time = "eve"; state.sel = null; fly([44.725, -63.77], 11); }
  render();
}
function selectStation(id) { const s = stationById(id); state.sel = { type: "station", id }; if (["er", "qeii"].includes(state.view)) state.view = "crew"; render(); if (!map.getBounds().pad(-.1).contains([s.lat, s.lon])) fly([s.lat, s.lon], 12); }
function selectPoint(lat, lon, move) {
  const h = Model.hexAt(lon, lat);
  if (h < 0) { state.sel = null; render(); $("#place").innerHTML = "<h2>Nobody lives right here</h2><p>There are no census residents within about a kilometre of that spot. Try somewhere coloured.</p>"; return; }
  const [x, y] = Model.centre(h), far = map.distance([y, x], [lat, lon]) > 260;
  state.sel = { type: "hex", hex: h, far }; render(); if (move) fly([y, x], Math.max(map.getZoom(), 13));
}
function placeSite(lat, lon) {
  const node = Model.nearestNode(lon, lat); state.placing = false; map.getContainer().style.cursor = "";
  if (node.metres > 3000) { drawLab(); $("#lab").insertAdjacentHTML("beforeend", '<p class="small">No road within 3 km of that spot. Try closer to a road.</p>'); return; }
  const h = Model.hexAt(node.lon, node.lat, 20000);
  state.site = { lat: node.lat, lon: node.lon, times: Model.searchFrom(node.node), where: h >= 0 ? H.communities[H.com[h]] : "this area" };
  siteMarker?.remove();
  siteMarker = L.marker([node.lat, node.lon], { icon: L.divIcon({ className: "st-icon", html: '<svg viewBox="0 0 30 30" width="30" height="30"><path d="M15 2l3.8 8.6 9.4.9-7.1 6.2 2.1 9.2L15 22.1l-8.2 4.8 2.1-9.2-7.1-6.2 9.4-.9z" fill="#2dd4bf" stroke="#0b0f16" stroke-width="1.8"/></svg>', iconSize: [30, 30] }), alt: "Trial station", zIndexOffset: 900 }).bindTooltip("Trial station with a 24/7 crew").addTo(map);
  state.sel = null; state.view = "change"; render();
}
function goCommunity(name) {
  const p = app.meta.labels[name]; if (!p) return; $("#community-select").value = name;
  const ci = H.communities.indexOf(name); let best = -1; for (let h = 0; h < Model.n; h++) if (H.com[h] === ci && (best < 0 || H.pop[h] > H.pop[best])) best = h;
  if (best < 0) return; const [x, y] = Model.centre(best); state.sel = { type: "hex", hex: best }; render(); fly([y, x], 13);
  if (window.scrollY > 500) $(".map-card").scrollIntoView({ behavior: calm ? "auto" : "smooth" });
}

/* ---------- sections below the map ---------- */
function drawFindings() {
  const c = res.clock, p = res.scenarios.dec14, e = res.ed, f = app.meta.fires;
  const items = [
    [`${near(c.later)} <small>people wait longer after hours</small>`, `Seven stations have a crew only on weekdays from 7:00 to 5:30. The rest of the week, volunteers travel to the station first, which adds about ${c.later_avg.toFixed(0)} minutes for these residents. That covers ${Math.round(f.off_hours_share_of_week)}% of the week, and ${Math.round(100 * f.off_hours / f.total)}% of the ${nf.format(f.total)} fires in HRFE's public log since 2019.`, "See where", () => { state.view = "added"; state.sel = null; render(); flyHome(); }],
    [`${near(p.sooner)} sooner, ${near(p.later)} later <small>on nights and weekends</small>`, `Under the modelled Dec. 14, 2026 baseline, the scheduled 24/7 crew move takes the crew from Station 65 in Upper Tantallon to Station 50 in Hammonds Plains. By resident count, more people lose than gain on nights and weekends; for those reached later, mainly around Upper Tantallon, the wait grows by about ${p.later_avg.toFixed(1)} minutes. HRFE points to higher density and call volume around Station 50 and a strong volunteer group at Station 65.`, "See the before", () => setPreset("before")],
    [`${near(e.longer_overnight)} <small>people have a longer drive to an ER after midnight</small>`, `Cobequid's emergency department in Lower Sackville is open from 7 a.m. to midnight. Overnight, these residents drive ${e.longer_avg.toFixed(0)} minutes further on average, mostly to Halifax or Dartmouth. Bedford and Sackville are affected most.`, "Show overnight ERs", () => { state.view = "er"; state.time = "late"; state.sel = null; render(); fly([44.75, -63.66], 11); }],
  ];
  $("#findings").innerHTML = items.map((x, i) => `<article class="finding"><div class="number">${x[0]}</div><p>${x[1]}</p><button class="ghost" data-f="${i}">${x[2]}</button></article>`).join("");
  $$("[data-f]").forEach((b) => b.addEventListener("click", () => { items[+b.dataset.f][3](); $(".map-card").scrollIntoView({ behavior: calm ? "auto" : "smooth" }); }));
}

function drawNext() {
  const r = res.next_station.slice(0, 10), max = r[0].minutes, up = res.next_station.find((x) => x.id === 65);
  $("#next-intro").textContent = `HRFE has been converting stations one at a time: Middle Musquodoboit in 2024, Upper Tantallon in 2025, Hammonds Plains scheduled for December 2026. This ranks what each further conversion would save on nights and weekends once West Bedford Station 1 opens. The top of the list is Station 65, which is scheduled to lose its 24/7 crew under the modelled baseline.`;
  $("#next-chart").innerHTML = r.map((x) => `<div class="bar-row"><div class="bar-label"><button data-next="${x.id}">Station ${x.id}, ${esc(x.name)}</button><small>${x.staffing === "weekday" ? "weekday crew" : "volunteers"}</small></div>
    <div class="bar-track"><div class="bar-fill" style="width:${(100 * x.minutes / max).toFixed(1)}%"></div></div>
    <div class="bar-value">${near(x.sooner)} people, ${x.avg.toFixed(1)} min sooner each</div></div>`).join("");
  $("#next-note").textContent = "Bars show people multiplied by minutes saved. This measures first-crew arrival only. It leaves out cost, call volume, volunteer strength and the 14-firefighter response a structure fire needs, all of which HRFE weighs. For Stations 50 and 65, HRFE points to higher population density and more calls around Station 50, and a strong volunteer group at Station 65.";
  $$("[data-next]").forEach((b) => b.addEventListener("click", () => {
    state.preset = "custom"; state.change = { ...PRESETS.plan.change, [b.dataset.next]: "crew24" }; if (+b.dataset.next === 65) state.preset = "keep", state.change = { ...PRESETS.keep.change };
    state.view = "change"; if (state.time === "day") state.time = "eve"; state.sel = null; const s = stationById(b.dataset.next); render(); fly([s.lat, s.lon], 11); $(".map-card").scrollIntoView({ behavior: calm ? "auto" : "smooth" });
  }));
}

function drawScore() {
  const d = res.day, n = res.night;
  $("#score-intro").textContent = "In rural areas, council's target is 13 minutes when a career crew is on duty and 17.5 minutes when volunteers respond. When the crew goes home, the target relaxes too. The share meeting it barely moves, even though people wait longer.";
  $("#score-table").innerHTML = `<table><thead><tr><th>Rural residents</th><th>Weekday daytime</th><th>Nights and weekends</th></tr></thead><tbody>
    <tr><td>Within the council target</td><td>${d.meets_rural.toFixed(0)}%</td><td>${n.meets_rural.toFixed(0)}%</td></tr>
    <tr><td>Typical wait for the first crew</td><td>${d.median_rural.toFixed(1)} min</td><td>${n.median_rural.toFixed(1)} min</td></tr>
    <tr><td>Reached within 13 minutes</td><td>${d.within_rural[1].toFixed(0)}%</td><td>${n.within_rural[1].toFixed(0)}%</td></tr></tbody></table>
    <p class="muted small">Modelled for ${near(res.rural_population)} residents of areas under 100 people per km², HRM's own urban–rural threshold. A useful scorecard would publish the wait itself beside the target result.</p>`;
}

function drawBridges() {
  const q = res.qeii, rows = [["open", "Both open"], ["mackay", "MacKay closed"], ["macdonald", "Macdonald closed"], ["both", "Both closed"]];
  $("#bridge-intro").textContent = "Fire coverage barely depends on the bridges because both sides of the harbour have stations. The QEII is different: it is the only adult Level 1 trauma centre in Nova Scotia. This is the average drive there from Dartmouth homes.";
  $("#bridge-chart").innerHTML = rows.map(([k, l]) => `<div class="bar-row"><div class="bar-label">${l}</div><div class="bar-track"><div class="bar-fill" style="width:${(100 * q[k].dartmouth / q.both.dartmouth).toFixed(1)}%"></div></div><div class="bar-value">${q[k].dartmouth.toFixed(0)} min</div></div>`).join("")
    + `<p class="muted small">Either bridge can stand in for the other when roads are clear. The model does not add the congestion a closure causes, so real single-closure delays would be longer. Vehicles over 3,200 kg cannot normally use the Macdonald.</p><button class="ghost" id="show-bridges">Show on the map</button>`;
  $("#show-bridges").addEventListener("click", () => { state.view = "qeii"; state.bridge = "both"; state.sel = null; render(); fly([44.68, -63.55], 11); $(".map-card").scrollIntoView({ behavior: calm ? "auto" : "smooth" }); });
}

const COLS = [["name", "Community"], ["pop", "Residents"], ["day", "Weekday daytime"], ["night", "Nights and weekends"], ["add", "Added after hours"], ["plan", "Nights, West Bedford open"], ["s65", "Aged 65+"]];
function drawTable() {
  const q = $("#community-filter").value.trim().toLowerCase(), small = $("#small-places").checked || q, [key, dir] = state.sort;
  let rows = res.communities.map((r) => ({ ...r, add: r.night - r.day })).filter((r) => (small || r.pop >= 500) && r.name.toLowerCase().includes(q));
  rows.sort((a, b) => dir * (key === "name" ? a.name.localeCompare(b.name) : a[key] - b[key]));
  const total = rows.length, show = state.allRows || q ? rows : rows.slice(0, 12);
  const cell = (v) => `<span class="pill"><i style="background:${BAND[bucket(v * 60, app.meta.bands)]}"></i>${v.toFixed(1)}</span>`;
  $("#community-table").innerHTML = `<caption class="muted small" style="text-align:left;padding-bottom:.4rem">Showing ${show.length} of ${total} communities. Minutes from the call to the first crew.</caption>
    <thead><tr>${COLS.map(([k, l]) => `<th scope="col" ${key === k ? `aria-sort="${dir > 0 ? "ascending" : "descending"}"` : ""} class="${["s65", "plan", "pop", "add"].includes(k) ? "hide-s" : ""}"><button data-sort="${k}">${l}</button></th>`).join("")}</tr></thead>
    <tbody>${show.map((r) => `<tr><td><button data-go="${esc(r.name)}">${esc(r.name)}</button></td><td class="hide-s">${near(r.pop)}</td><td>${cell(r.day)}</td><td>${cell(r.night)}</td><td class="hide-s">${r.add >= .1 ? "+" + r.add.toFixed(1) : "0"}</td><td class="hide-s">${cell(r.plan)}</td><td class="hide-s">${r.s65.toFixed(0)}%</td></tr>`).join("")}</tbody>`;
  $("#more-rows").hidden = !!q || total <= 12; $("#more-rows").textContent = state.allRows ? "Show fewer" : `Show all ${total}`;
  $$("[data-sort]").forEach((b) => b.addEventListener("click", () => { const k = b.dataset.sort; state.sort = [k, state.sort[0] === k ? -state.sort[1] : k === "name" ? 1 : -1]; drawTable(); $(`[data-sort="${k}"]`).focus(); }));
  $$("[data-go]").forEach((b) => b.addEventListener("click", () => goCommunity(b.dataset.go)));
}

function drawChecks() {
  const c = res.checks, s = res.sensitivity, mmss = (x) => `${Math.floor(x / 60)}:${String(Math.round(x % 60)).padStart(2, "0")}`;
  const items = [
    [`${c.prime_match.toFixed(0)}%`, "of residents get the same first station from the model as from HRFE's own response-zone map."],
    [`${mmss(c.model_p90_urban)} vs ${mmss(c.hrfe_p90_urban)}`, "Urban drive time at the 90th percentile: model, then HRFE's measured result for 2019 to June 2024."],
    [`${mmss(c.model_p90_rural)} vs ${mmss(c.hrfe_p90_rural)}`, "The same comparison for rural areas. The model is optimistic here, so read rural times as best cases."],
    [`${near(s.slower.dec14_later)} to ${near(s.faster.dec14_later)}`, `residents reached later by the 14 December crew move if every truck drove 15% slower or faster. The map shows ${near(res.scenarios.dec14.later)}. The finding does not hinge on speed.`],
  ];
  $("#checks").innerHTML = items.map(([a, b]) => `<div class="check"><strong>${a}</strong><span>${b}</span></div>`).join("");
}

function drawMethods() {
  const m = app.meta;
  const items = [
    ["What the minutes include", `Call handling (90 seconds), leaving the station (90 seconds for a crew on duty, 6 minutes for volunteers) and the drive. The first two are council's target times, not measurements, and HRFE does not always meet them. A volunteer who lives next door or is away at work would change the result.`],
    ["Who staffs each station", `HRFE's 2024 Standards of Cover lists every station's model: 22 with a crew around the clock, 7 with a weekday crew, 22 with volunteers. Later conversions come from HRFE budgets. Station 50 was scheduled to receive the 24/7 crew from Station 65 on 14 December 2026, as reported after a meeting with HRFE; no independent confirmation was found as of 29 December 2026, so this page treats that scheduled move as the modelled baseline. West Bedford Station 1's building was due for handover on 17 December 2026, with career staffing expected in February or March 2027, modelled here as a 24/7 crew.`],
    ["Where people live", `Each census block's 2021 population is spread over its civic addresses (${nf.format(m.addresses)} points), then grouped into ${nf.format(m.hexes)} small hexagons. That keeps rural residents on their roads instead of smearing them across forest. HRM has grown since 2021, especially in West Bedford, so counts there are low.`],
    ["How drives are timed", `Shortest paths on OpenStreetMap roads from September 2026, using posted limits where mapped. Trucks average 70% of the limit on local streets and up to 100% on highways. General traffic, used for hospital drives, is 15% slower. Congestion, weather and road work are not modelled.`],
    ["Which hospitals count", `The Infirmary, Dartmouth General, Cobequid and Twin Oaks in Musquodoboit Harbour, plus Truro, Windsor and Sherbrooke for the edges of HRM. Twin Oaks is staffed by nurses and paramedics overnight and sometimes closes. Sheet Harbour and Middle Musquodoboit have urgent treatment centres, which are not counted. The IWK, for children, is close to the Infirmary.`],
    ["What the scenarios assume", `Only the staffing you change is different. Volunteers stay available at every station that has them, and nobody else moves. The trial station finds real shortest paths on a simplified road network in your browser, typically within 10 seconds of the full model.`],
    ["What is missing", `Ambulances: EHS does not publish where they are posted. Busy crews: every station is assumed ready. Flood exposure: HRM's region-wide flood layers need a sign-in. About ${near(m.excluded.other_department)} residents near Enfield and Milford are left out because neighbouring departments respond first, and ${near(m.excluded.no_road)} have no mapped road nearby.`],
    ["Targets and standards", `Bands follow HRM council's targets: 8 minutes from call to first crew in urban areas, 13 in rural areas with a crew on duty and 17.5 with volunteers, 90% of the time. NFPA 1710's 4-minute drive standard covers career departments and is a secondary reference: ${res.travel_only.all_within[0].toFixed(0)}% of residents are within a 4-minute drive of any station.`],
  ];
  $("#methods").innerHTML = items.map(([a, b]) => `<div><h3>${a}</h3><p>${b}</p></div>`).join("");
}

/* ---------- start ---------- */
async function init() {
  const get = (f) => fetch(`data/processed/${f}`).then((r) => { if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); });
  const [hexes, a, r, graph] = window.__DATA__ || await Promise.all(["hexes.json", "app.json", "results.json", "graph.json"].map(get));
  app = a; res = r; Model.init(hexes, app, graph); H = Model.hexes;

  map = L.map("map", { zoomControl: true, minZoom: 7, maxZoom: 16, zoomAnimation: !calm, fadeAnimation: !calm }).fitBounds(HOME, { padding: [8, 8] });
  map.createPane("hex").style.zIndex = 350; const lp = map.createPane("labels"); lp.style.zIndex = 380; lp.style.pointerEvents = "none";
  // Esri dark canvas, as in the Transit Explorer (CARTO tiles ask for an API key).
  const esri = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/";
  L.tileLayer(esri + "World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", { maxZoom: 16, attribution: "Esri, HERE, Garmin, © OpenStreetMap contributors" }).addTo(map);
  L.tileLayer(esri + "World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxZoom: 16, pane: "labels" }).addTo(map);
  stationLayer = L.layerGroup().addTo(map); hexLayer = new HexLayer();

  const hash = new URLSearchParams(location.hash.slice(1));
  if (TIMES[hash.get("time")]) state.time = hash.get("time");
  if (PRESETS[hash.get("test")]) { state.preset = hash.get("test"); state.change = { ...PRESETS[state.preset].change }; }
  if (["crew", "added", "change", "er", "qeii"].includes(hash.get("view"))) state.view = hash.get("view");
  if (["macdonald", "mackay", "both"].includes(hash.get("bridge"))) state.bridge = hash.get("bridge");

  $("#community-select").innerHTML = '<option value="">Go to a community…</option>' + H.communities.map((c) => `<option>${esc(c)}</option>`).join("");
  hexLayer.addTo(map); render();
  $$("[data-time]").forEach((b) => b.addEventListener("click", () => { state.time = b.dataset.time; render(); }));
  $$("[data-view]").forEach((b) => b.addEventListener("click", () => { if (b.dataset.view === "change" && !active()) return setPreset("plan"); state.view = b.dataset.view; if (state.sel?.type === "station") state.sel = null; render(); }));
  $$("[data-bridge]").forEach((b) => b.addEventListener("click", () => { state.bridge = b.dataset.bridge; render(); }));
  $("#show-stations").addEventListener("change", render); $("#show-older").addEventListener("change", render);
  $("#community-select").addEventListener("change", (e) => e.target.value && goCommunity(e.target.value));
  $("#locate").addEventListener("click", () => {
    const b = $("#locate"), say = (t) => { b.textContent = t; setTimeout(() => { b.textContent = "Use my location"; }, 4000); };
    if (!navigator.geolocation) return say("Location unavailable");
    navigator.geolocation.getCurrentPosition((p) => { if (Model.hexAt(p.coords.longitude, p.coords.latitude, 5000) < 0) say("You are outside HRM"); else selectPoint(p.coords.latitude, p.coords.longitude, true); }, () => say("Location not shared"));
  });
  map.on("click", (e) => state.placing ? placeSite(e.latlng.lat, e.latlng.lng) : selectPoint(e.latlng.lat, e.latlng.lng));
  map.on("zoomend", drawMarkers);
  const tip = L.tooltip({ direction: "top", offset: [0, -6], opacity: 1 }); let last = -1;
  map.on("mousemove", (e) => {
    const h = Model.hexAt(e.latlng.lng, e.latlng.lat, 230); if (h === last) return; last = h;
    if (h < 0) { map.closeTooltip(tip); return; }
    const v = state.view, d = v === "added" ? cur.night.A[h] - cur.day.A[h] : cur.now.A[h] - cur.today.A[h];
    const text = v === "crew" ? `${min1(cur.now.A[h])} min</b> to first crew` : v === "er" ? `${Math.round(cur.er.t[h] / 60)} min</b> to ${esc(app.eds[cur.er.k[h]].short)}` : v === "qeii" ? `${Math.round(cur.er.inf[h] / 60)} min</b> to the Infirmary`
      : Math.abs(d) < 30 ? "No real change</b>" : `${min1(Math.abs(d))} min ${d > 0 ? "longer" : "sooner"}</b>`;
    const [x, y] = Model.centre(h); tip.setLatLng([y, x]).setContent(`<b>${text}<br>${esc(H.communities[H.com[h]])}, about ${near(Math.max(1, H.pop[h]))} residents`); map.openTooltip(tip);
  });
  map.on("mouseout", () => { last = -1; map.closeTooltip(tip); });
  $("#community-filter").addEventListener("input", drawTable); $("#small-places").addEventListener("change", drawTable);
  $("#more-rows").addEventListener("click", () => { state.allRows = !state.allRows; drawTable(); });
  drawFindings(); drawNext(); drawScore(); drawBridges(); drawTable(); drawChecks(); drawMethods();
  document.documentElement.dataset.ready = "1";
}
init().catch((err) => {
  $("#place").innerHTML = `<h2>The data did not load</h2><p>${esc(err.message)}</p><p>From the project folder, run <code>python3 -m http.server 8000</code> and open http://localhost:8000.</p>`;
});
