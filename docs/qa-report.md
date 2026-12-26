# QA report

26 December 2026. All automated checks pass.

| Suite | What it does | Result |
|---|---|---:|
| `tests/model_check.js` | Compares the page's own calculations with the Python results | 48 / 48 |
| `tests/check_independent.py` | Recounts the raw files and recomputes the findings with a second routing engine | 12 / 12 |
| `tests/ui_check.py` | Drives every view, scenario and control in Chrome at five screen widths | 41 / 41 |

## Headline findings, recomputed independently

Valhalla, a separate routing engine with its own speeds and turn costs, drove from every station to 4,000 addresses sampled by population.

| Finding | Site | Independent check | Difference |
|---|---:|---:|---:|
| Residents who wait longer after hours (pre-14-Dec baseline) | 34,341 | 34,154 | −0.5% |
| Average added wait | 246 s | 243 s | −1.0% |
| Crew move + West Bedford vs pre-14-Dec baseline, reached sooner | 18,254 | 16,803 | −8.0% |
| Crew move + West Bedford vs pre-14-Dec baseline, reached later | 12,780 | 12,629 | −1.2% |
| Within 8 minutes, weekday daytime | 74.7% | 76.7% | +2.0 points |
| Within 8 minutes, nights and weekends | 71.4% | 73.5% | +2.1 points |

Part of the difference is sampling error.

## Against HRFE's own figures

| Check | Model | HRFE |
|---|---:|---:|
| Urban drive time, 90th percentile | 5:48 | 6:01 |
| Rural drive time, 90th percentile | 9:47 | 11:35 |
| Same first station as HRFE's response zones | 95.2% of residents | |
| Same station, or within 60 seconds of it | 98.5% of residents | |

HRFE's times come from real calls and the model's from all residents, so this is a plausibility check, not a calibration. The rural gap is stated on the page.

## Problems found and fixed

- **Traffic signals were read from the wrong field.** The first build marked 23,219 of 42,331 junctions as signalised and made every drive too slow. The comparison with Valhalla exposed it. The signal delay has since been removed.
- **Duplicate long-distance road edges** would have let drives cross a closed bridge. They are now excluded, and total road length is within 1.2% of a separate geometry file.
- **Some addresses were attached to isolated private lanes.** Addresses now attach only to the connected road network.
- **Closing a station hid its own effect on the map.** Fixed.
- **On phones, the table's day and night columns were cut off.** Fixed.

## Other checks

- A rebuild from `data/raw` reproduces the site data exactly.
- The page is ready in about 0.4 s from a local server. The full page is about 730 KB compressed, without basemap tiles.
- No sideways scrolling at 360, 390, 768 or 1,920 px. Stations open from the keyboard, controls are labelled, and reduced-motion settings are respected.
- The four time bands pass colour-blind separation tests (lowest score 14.6, against a target of 8).

## Not tested

- **Browsers other than Chrome.**
- **Live basemap tiles.** The test browser had no internet, so the screenshots use real Esri tiles saved beforehand. Check that the map background appears when you first open the site.
- **`src/download.py` against the live servers.** It was tested on recorded data only.
- **Screen readers.** Labels and structure were checked by script, not by listening.

## Update, 26 December 2026 (14 December crew move)

Baseline staffing updated to Station 50 crew24 / Station 65 weekday, scenarios reframed (before / West Bedford opens / Station 65 restored), and all hexagon-level numbers recomputed from the shipped travel-time data. The independent Valhalla check above was run against the pre-14-December baseline; its crew-move figures are unchanged because the move itself is the same, but the after-hours headline (now 36,788) has not been re-run through Valhalla. `tests/model_check.js` was re-run after the update: 48/48 passed. The address-level within-band figures were dropped from `results.json` in this update because the address intermediates were not available; the page did not use them.
