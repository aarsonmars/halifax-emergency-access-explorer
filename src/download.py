#!/usr/bin/env python3
"""Step 0 (optional). Refresh data/raw from the live public sources.

The project ships with dated snapshots, so you only need this to update them:

    python3 src/download.py            # HRM layers and census
    python3 src/download.py --roads    # also the OpenStreetMap road tiles

stations.csv and hospitals.csv are edited by hand because staffing and opening
hours come from council documents and web pages, not from a data feed. The
script prints any difference between stations.csv and HRM's Fire Stations layer.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
ARCGIS = "https://services2.arcgis.com/11XBiaBYA9Ep0yNJ/arcgis/rest/services"
ROADS = ("https://github.com/rodexyh/guzzle-roads/releases/download/v1/roads-ca-ns-5598f5da08620d97.tar.xz",
         "5598f5da08620d97f0d7372231312c402176e6d5129709d3119ca52dd7ee9341")


def get(url, tries=4):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            return urllib.request.urlopen(req, timeout=120).read()
        except OSError:
            if k == tries - 1:
                raise
            time.sleep(2 ** k)


def layer(service, fields, page=2000, number=0, order="OBJECTID", **extra):
    out, offset = [], 0
    while True:
        q = dict(where="1=1", outFields=fields, outSR=4326, f="json", orderByFields=order, resultOffset=offset, resultRecordCount=page, **extra)
        d = json.loads(get(f"{ARCGIS}/{service}/FeatureServer/{number}/query?{urllib.parse.urlencode(q)}"))
        if "error" in d:
            raise RuntimeError(f"{service}: {d['error']}")
        out += d["features"]
        if len(d["features"]) < page and not d.get("exceededTransferLimit"):
            return out
        offset += len(d["features"])


def save(name, data):
    b = data if isinstance(data, bytes) else data.encode()
    if name.endswith(".gz"):
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as f:
            f.write(b)
        b = buf.getvalue()
    (RAW / name).write_bytes(b); print(f"{name:34s}{len(b):>10,} bytes")


def table(header, rows):
    s = io.StringIO(); w = csv.writer(s, lineterminator="\n"); w.writerow(header); w.writerows(rows); return s.getvalue()


def rings(f):
    return [[[round(x, 5), round(y, 5)] for x, y in r] for r in f["geometry"]["rings"]]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--roads", action="store_true"); a = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    dump = lambda o: json.dumps(o, separators=(",", ":"))

    f = layer("Census_2021_Dissemination_Blocks", "DBUID,DBPOP2021,DBTDWELL20,DBAREA,DBRPLAT,DBRPLONG", order="DBUID", page=500, geometryPrecision=5, maxAllowableOffset=0.00003)
    A = [x["attributes"] for x in f]
    save("census_db.csv", table(["DBUID", "POP", "DWELL", "AREA", "LAT", "LON"], [[r["DBUID"], r["DBPOP2021"], r["DBTDWELL20"], f"{float(r['DBAREA']):.4f}", f"{float(r['DBRPLAT']):.5f}", f"{float(r['DBRPLONG']):.5f}"] for r in A]))
    save("census_db_polygons.json.gz", dump([{"DBUID": x["attributes"]["DBUID"], "rings": rings(x)} for x in f]))

    f = layer("Census_2021_Population_Age_Range", "DAUID,AGE_TOTAL,AGE_65_OVER,AGE_85_OVER", number=1, returnGeometry="false")
    save("census_da_age.csv", table(["DAUID", "AGE_TOTAL", "AGE_65_OVER", "AGE_85_OVER"], [["" if x["attributes"][k] is None else x["attributes"][k] for k in ("DAUID", "AGE_TOTAL", "AGE_65_OVER", "AGE_85_OVER")] for x in f]))

    f = layer("CivicAddresses", "OBJECTID,GSA_NAME,ADD_LOC", geometryPrecision=6)
    rows = sorted([round(x["geometry"]["x"], 5), round(x["geometry"]["y"], 5), x["attributes"]["GSA_NAME"] or "", x["attributes"]["ADD_LOC"] or ""] for x in f if x.get("geometry"))
    save("civic_points.csv.gz", table(["lon", "lat", "gsa_name", "add_loc"], sorted(rows, key=lambda r: (r[2], r[0], r[1]))))

    f = layer("Fire_Response_Zones", "PRIME,DIVISION,FDMID,SDATE", geometryPrecision=5, maxAllowableOffset=0.00005)
    save("fire_response_zones.json.gz", dump([dict(x["attributes"], rings=rings(x)) for x in f]))
    f = layer("HRFE_Fire_Cause_and_Origin", "INCIDENT_NUMBER,INCIDENT_DATETIME,FINAL_INCIDENT_TYPE,NATURE_OF_INCIDENT,PROPERTY_INVOLVED", page=1000, order="OBJECT_ID")
    save("fire_cause_origin.json.gz", dump([x["attributes"] for x in f]))

    mine = {int(r["station"]): r for r in csv.DictReader(open(RAW / "stations.csv", encoding="utf8"))}
    live = {int(re.match(r"Fire Station (\d+)", x["attributes"]["LABEL"]).group(1)): x for x in layer("FireStations", "OBJECTID,LABEL,ADDRESS,TYPE")}
    for n in sorted((set(mine) | set(live)) - {1}):
        if n not in live or n not in mine:
            print(f"CHECK station {n}: only in {'stations.csv' if n in mine else 'the HRM layer'}")
        elif live[n]["attributes"]["TYPE"] != mine[n]["hrm_type"]:
            print(f"CHECK station {n}: HRM says {live[n]['attributes']['TYPE']}, stations.csv says {mine[n]['hrm_type']}")

    if a.roads:
        b = get(ROADS[0]); assert hashlib.sha256(b).hexdigest() == ROADS[1], "road tiles failed their checksum"
        save("osm_roads_ns_valhalla.tar.xz", b)


if __name__ == "__main__":
    main()
