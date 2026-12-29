# Halifax Emergency Access Explorer

An interactive map of how long the first fire crew takes to reach each part of Halifax, and what changes when the weekday crews go off duty at 5:30 p.m.

**Live:** https://sagarbhandari.name.np/halifax-emergency-access-explorer/

This is an illustrative planning model. It is not official HRM, Halifax Regional Fire & Emergency (HRFE) or EHS information, and it does not use measured response times for individual calls.

## Run it

From this folder:

```bash
python3 -m http.server 8000
```

On Windows, use `py -m http.server 8000`. Then open <http://localhost:8000>. Opening `index.html` directly will not work, because browsers block local data files. The basemap needs an internet connection.

## Main findings

- **36,800 people wait about 4 minutes longer after hours.** Seven stations have a crew only on weekdays.
- **Under the modelled Dec. 14, 2026 baseline, the scheduled crew move reaches 10,200 people sooner and 12,800 later** on nights and weekends. The scheduled move takes the 24/7 crew from Upper Tantallon (Station 65) to Hammonds Plains (Station 50); by resident count more people lose than gain, though HRFE cites density, call volume and Station 65's volunteer strength. West Bedford Station 1, expected to be staffed in February–March 2027, would reach a further 9,800 people sooner.
- **113,800 people have a longer drive to an emergency department after midnight,** by 12 minutes on average, when Cobequid closes.
- **The rural scorecard hides the change.** About 90% of rural residents are within council's target day and night, but the typical wait grows from 9.8 to 11.6 minutes, because the target is looser when volunteers respond.

## Rebuild the data

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
.venv/bin/python src/run_all.py                # about 15 seconds
```

To refresh the source data first, run `src/download.py`. It has not yet been run against the live servers.

**When a station's staffing changes,** edit `staffing` in `data/raw/stations.csv` (`crew24`, `weekday` or `volunteer`) and rerun `src/run_all.py`. When West Bedford Station 1 opens, also update the scenario list at the top of `js/app.js`, the `BEFORE` and `PLAN` settings in `src/results.py`, and the matching text on the page. The modelled staffing baseline is Dec. 14, 2026, when Station 50 was scheduled to move to 24/7 and Station 65 to revert to weekdays; that move was reported by MLA Rick Burns on 27 Nov 2026 after meeting HRFE, and no independent confirmation was found as of 29 Dec 2026.

## Test it

```bash
node tests/model_check.js                      # page maths against the Python results
python3 tests/check_independent.py             # headline findings with a second routing engine
python3 tests/ui_check.py                      # views, controls and layouts in a browser
```

The second needs `pyvalhalla==3.6.3` and a completed rebuild. The third needs `playwright`.

## Layout

| Path | Contents |
|---|---|
| `index.html`, `css/`, `js/`, `vendor/` | The static site |
| `data/processed/` | The four files the site loads |
| `data/raw/` | Dated source snapshots |
| `src/` | The Python pipeline |
| `docs/` | Revised spec, data audit, methods, QA report, screenshots |

Only `index.html`, `css/`, `js/`, `vendor/`, `img/` and `data/processed/` are needed to host the site.

## Licences

- Contains information licenced under the [Open Government Licence—Halifax](https://data-hrm.hub.arcgis.com/pages/open-data-licence).
- Road data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). `data/raw/osm_roads_ns_valhalla.tar.xz` and `data/processed/graph.json` are derived from it and carry the same licence.
- Population: Statistics Canada, 2021 Census.
- Leaflet 1.9.4, BSD 2-Clause.
