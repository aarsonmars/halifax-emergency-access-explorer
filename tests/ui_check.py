#!/usr/bin/env python3
"""Browser checks: every view, scenario, control and layout. Needs playwright + Chrome.

    pip install playwright && python3 tests/ui_check.py [chrome-path] [screenshot-folder]
"""
import functools
import http.server
import json
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CHROME = sys.argv[1] if len(sys.argv) > 1 else None
RES = json.loads((ROOT / "data/processed/results.json").read_text())
fails, count = 0, 0


def ok(name, cond, note=""):
    global fails, count
    count += 1; fails += not cond
    print(("PASS  " if cond else "FAIL  ") + name + (f"  [{note}]" if note != "" else ""))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/"
near = lambda v: f"{round(v / 100) * 100:,}" if v >= 10000 else f"{round(v / 50) * 50:,}"
PIX = """() => { const c = document.querySelector('.leaflet-hex-pane canvas'), g = c.getContext('2d'), d = g.getImageData(0,0,c.width,c.height).data; let n = 0, s = 0;
  for (let i = 3; i < d.length; i += 40) if (d[i]) { n++; s = (s * 31 + d[i-3] * 7 + d[i-2] * 3 + d[i-1]) % 1000003; } return [n, s]; }"""


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(**({"executable_path": CHROME} if CHROME else {}), args=["--no-sandbox"])

        def page(w, h, **k):
            c = b.new_context(viewport=dict(width=w, height=h), reduced_motion="reduce", **k); pg = c.new_page(); pg.errs = []
            pg.on("pageerror", lambda e: pg.errs.append(str(e)))
            pg.on("console", lambda m: pg.errs.append(m.text) if m.type == "error" and "ERR_" not in m.text else None)
            t = time.time(); pg.goto(URL); pg.wait_for_function("document.documentElement.dataset.ready==='1'"); pg.ready = time.time() - t; return pg
        pg = page(1440, 900)
        ok("page ready in under 3 s from a local server", pg.ready < 3, f"{pg.ready:.2f} s")
        seen = {}
        for v in ("crew", "added", "er", "qeii"):
            pg.click(f"[data-view={v}]"); n, s = pg.evaluate(PIX); seen[v] = s; ok(f"view '{v}' draws hexagons", n > 5000, n)
        ok("each view paints a different map", len(set(seen.values())) == 4)
        ok("bridge buttons appear only for the QEII view", pg.is_visible("#bridge-group"))
        pg.click("[data-view=added]"); ok("after-hours panel matches results.json", near(RES["clock"]["later"]) in pg.inner_text("#place")); pg.click("[data-view=qeii]")
        base = pg.inner_text("#place"); pg.click("[data-bridge=both]"); ok("closing both bridges changes the result", pg.inner_text("#place") != base)
        pg.click("[data-view=er]"); ok("bridge buttons hidden again", not pg.is_visible("#bridge-group"))
        pg.click("[data-time=late]"); ok("overnight ER text mentions the Cobequid closure", "closed from midnight" in pg.inner_text("#place"))
        pg.click("[data-view=crew]"); pg.click("[data-time=day]"); d = RES["day"]; ok("daytime panel matches results.json", f"{round(d['within'][0])}%" in pg.inner_text("#place"), d["within"][0])
        for k, r in (("before", RES["scenarios"]["before"]), ("plan", RES["scenarios"]["plan"]), ("keep", RES["scenarios"]["keep_both"])):
            pg.click(f"[data-preset={k}]"); t = pg.inner_text("#place"); s = r["vs_today"]
            ok(f"scenario '{k}' shows {near(s['sooner'])} sooner and {near(s['later'])} later", near(s["sooner"]) in t and near(s["later"]) in t)
        pg.click("[data-preset=before]"); pg.click("[data-time=day]"); ok("before explains that weekdays do not change", "No real change" in pg.inner_text("#place"))
        ok("link remembers the scenario", "test=before" in pg.url, pg.url.split("#")[-1])
        pg.click("#reset-lab"); pg.click("[data-view=crew]")
        pg.evaluate("window.scrollTo(0,0)"); box = pg.locator("#map").bounding_box()
        pg.click("#place-site"); pg.mouse.click(box["x"] + 260, box["y"] + 300); pg.wait_for_timeout(150)
        ok("trial station reports residents reached sooner", "reached sooner" in pg.inner_text("#place"), pg.inner_text("#place .stat.sooner strong") if pg.locator("#place .stat.sooner").count() else "none"); pg.click("#reset-lab")
        icon = pg.locator(".st-icon[alt], .st-icon").nth(6); icon.focus(); pg.keyboard.press("Enter"); ok("stations open from the keyboard", pg.inner_text("#place h2").startswith("Station"), pg.inner_text("#place h2"))
        pg.select_option("#st-model", "closed"); ok("closing a station reports people reached later", "reached later" in pg.inner_text("#place")); pg.click("#reset-lab")
        pg.select_option("#community-select", "Porters Lake"); ok("community search opens the place", pg.inner_text("#place h2") == "Porters Lake")
        ok("place card splits day and night waits", "Nights and weekends" in pg.inner_text("#place"))
        rows = pg.locator("#community-table tbody tr"); ok("table starts with 12 rows", rows.count() == 12); pg.click("#more-rows"); ok("table expands", rows.count() > 50, rows.count())
        pg.fill("#community-filter", "sambro"); ok("table filter works", 0 < rows.count() < 10, rows.count()); pg.fill("#community-filter", "")
        pg.click("[data-sort=pop]"); ok("table sorts by population", "Halifax" in rows.first.inner_text())
        ok("three headline findings", pg.locator(".finding").count() == 3); ok("ten stations ranked", pg.locator("[data-next]").count() == 10)
        body = pg.inner_text("body"); ok("staffing baseline wording does not claim confirmation", "Modelled staffing baseline (Dec. 14, 2026)" in body and "Stations as staffed today" not in body and "today's staffing" not in body)
        ok("no unfilled values on the page", not any(x in pg.inner_text("body") for x in ("undefined", "NaN", "Infinity", "[object")))
        ok("every control has a name", pg.evaluate("[...document.querySelectorAll('button,select,input')].every(e => (e.innerText || e.getAttribute('aria-label') || e.labels?.[0]?.innerText || '').trim())"))
        ok("title, description, canonical and site name are set", pg.title() == "Halifax Emergency Access Explorer" and pg.locator("link[rel=canonical]").count() == 1 and pg.get_attribute("meta[property='og:site_name']", "content") == "Sagar Bhandari")
        ld = json.loads(pg.inner_text("script[type='application/ld+json']") or pg.evaluate("document.querySelector('script[type=\"application/ld+json\"]').textContent")); ok("JSON-LD has the name and no alternateName", ld["name"] == "Sagar Bhandari" and "alternateName" not in ld)
        ok("no script errors", not pg.errs, pg.errs[:2])
        for w, h in ((390, 844), (360, 740), (768, 1024), (1920, 1080)):
            q = page(w, h, **(dict(is_mobile=True, has_touch=True) if w < 700 else {})); sw = q.evaluate("document.documentElement.scrollWidth"); ok(f"no sideways scroll at {w}px", sw <= w, sw)
            if w < 700:
                small = q.evaluate("[...document.querySelectorAll('.controls button,.presets button')].filter(e=>e.offsetParent&&e.getBoundingClientRect().height<30).length"); ok(f"touch targets are at least 30px tall at {w}px", small == 0, small)
                q.tap("[data-preset=plan]"); ok(f"scenario works by touch at {w}px", "reached sooner" in q.inner_text("#place"))
        b.close()
    print(f"{count - fails}/{count} passed"); sys.exit(1 if fails else 0)


main()
