# Data audit

Checked live on 26 December 2026.

## Sources used

| Dataset | Records | Last edited | Licence | Source |
|---|---:|---|---|---|
| HRM Fire Stations | 52 (51 plus headquarters) | 12 Mar 2021 | OGL–Halifax | `FireStations/FeatureServer/0` |
| HRM Civic Addresses | 159,230 | 26 Dec 2026 | OGL–Halifax | `CivicAddresses/FeatureServer/0` |
| Census 2021 Dissemination Blocks | 3,504 (440,072 people) | 24 Jun 2026 | OGL–Halifax; Statistics Canada | `Census_2021_Dissemination_Blocks/FeatureServer/0` |
| Census 2021 Population Age Range | 610 areas | 7 May 2025 | OGL–Halifax; Statistics Canada | `Census_2021_Population_Age_Range/FeatureServer/1` |
| HRM Fire Response Zones | 296 | 20 Dec 2026 | OGL–Halifax | `Fire_Response_Zones/FeatureServer/0` |
| HRFE Fire Cause and Origin | 4,689 fires | 26 Dec 2026 | OGL–Halifax | `HRFE_Fire_Cause_and_Origin/FeatureServer/0` |
| Road network | 42,331 junctions, 93,210 directed edges in the study window | OSM of 28 Sep 2026 | ODbL 1.0 | Nova Scotia pack from [guzzle-roads](https://github.com/rodexyh/guzzle-roads), built from the Geofabrik extract |

HRM layers sit under `https://services2.arcgis.com/11XBiaBYA9Ep0yNJ/arcgis/rest/services/`.

## Documents used

| Fact | Source |
|---|---|
| Staffing model of each station | [HRFE Standards of Cover, Sept 2024](https://cdn.halifax.ca/media/90261), Table 7 |
| Career, composite or volunteer label | [HRM fire stations page](https://www.halifax.ca/safety-security/fire-emergency/fire-stations) |
| 22 volunteer, 14 composite 24/7, 7 weekday | [HRM volunteer recruitment page](https://www.halifax.ca/safety-security/fire-emergency/recruitment-volunteers). The other 8 are career stations |
| Weekday hours, 7:00 to 5:30 | [HRM wildfire follow-up page](https://www.halifax.ca/safety-security/emergency-management/moving-forward-2023-upper-tantallon-wildfire) |
| Council's response targets | [Council report, 11 Dec 2018](https://www.halifax.ca/sites/default/files/documents/city-hall/regional-council/181211rc1413.pdf) |
| Stations 38 and 65 converted, 50 to follow, 65 to revert | [HRFE 2025/26 budget](https://pub-halifax.escribemeetings.com/filestream.ashx?DocumentId=1193) |
| Station 65 still crewed 24/7 in Oct 2026; HRFE's reasons for the move | [Councillor Hartling, 30 Oct 2026](https://www.nancyhartling.ca/hrfe-budget-request-2027) |
| Station 50 move to 24/7 scheduled 14 Dec 2026; West Bedford staffing Feb–Mar 2027 | [MLA Rick Burns, 27 Nov 2026](https://rickburnsmla.ca/pockwock-road-fire-response-updates/), reporting a meeting with Halifax Fire |
| West Bedford Station 1 building Ready for Take-Over 17 Dec 2026 | [HRM Audit & Finance report, 20 Nov 2026](https://www.halifax.ca/sites/default/files/documents/city-hall/standing-committees/261120afsc1312.pdf) |
| West Bedford station (Station 1) | [HRM draft 2026/27 budget](https://www.halifax.ca/sites/default/files/documents/city-hall/budget-finances/draft-2026-27-budget-business-plan.pdf); [CBC](https://www.cbc.ca/news/canada/nova-scotia/halifax-considers-fast-tracking-new-upper-tantallon-firefighters-1.7134736) for the site |
| Measured 90th-percentile drive times | HRFE Standards of Cover 2024, Table 34 |
| Emergency department hours | [Nova Scotia Health](https://www.nshealth.ca/emergency-care) |
| One adult Level 1 trauma centre in the province | [Canadian Journal of Emergency Medicine](https://www.cambridge.org/core/product/33328FE84851DC7D7357337D0DB18B1E/core-reader) |

## Problems found, and what I did

- **The station layer has no staffing hours.** It says only career, composite or volunteer. The Standards of Cover table supplies the hours. The resulting 22 / 7 / 22 split matches the counts on HRM's recruitment page.
- **The station layer dates from 2021.** Every station was checked against the civic address with the same number. All are within 40 m, and the staffing labels match HRM's current web page.
- **Fire log times are labelled UTC but are local.** The year in every incident number matches the stored date. Converting from UTC would break six of them.
- **OpenStreetMap posts a speed limit on only part of the network.** For example, 25% of residential segments have one. The rest use the defaults in `docs/methods.md`.
- **OpenStreetMap maps traffic signals unevenly,** so signals are not timed separately.
- **OpenStreetMap's query server refused the request,** so OSM station points were not compared. HRM civic addresses were a stronger check.
- **The West Bedford site is 10 Science Park Drive**, confirmed in HRM's November 2026 committee report; Station 8 remains open and Station 1 is additional. Its exact staffing model is not stated in the sources found, so the model assumes a 24/7 crew.
- **The 14 December 2026 crew move is scheduled, not confirmed.** No post-14-December confirmation was found; the baseline treats the move as in effect and says so on the page.
- **HRM has grown since 2021.** HRFE now cites more than 500,000 residents, against 440,072 in the census. Counts are low where growth is fastest, especially West Bedford.

## Left out of the population

| Group | Residents | Reason |
|---|---:|---|
| Enfield and Milford edges | 790 | A neighbouring department responds first |
| No mapped road within 1 km | 381 | Islands and private lanes |

The model covers about 438,900 people, 99.7% of the census total.

## Go or no-go by feature

| Feature | Decision |
|---|---|
| First-crew arrival by time of day | Go |
| Staffing scenarios, the 14 Dec crew move and West Bedford opening | Go |
| Trial station anywhere on the road network | Go |
| Nearest open emergency department | Go |
| QEII access with bridges closed | Go, without congestion, and labelled that way |
| Seniors | Go, at dissemination-area level |
| Ambulances, flood, wildfire, 14-firefighter response | No-go. See `revised-spec.md` |

## How the data was collected

The build workspace could not reach the HRM or Statistics Canada servers directly. The HRM layers were read through a web browser from the public endpoints above and checked with SHA-256 on arrival. `src/download.py` requests the same endpoints for future refreshes. It was tested against the recorded data but **not yet against the live servers**, so check its output the first time you run it.
