# Methods and limitations

## First-crew arrival

For each place, station and time of day:

> 90 s call handling + turnout + drive time

Turnout is 90 s when a crew is on duty and 360 s when volunteers respond. The first crew is the lowest total across all stations. These allowances are council's targets for fire calls, not measured results.

Weekday stations count as crewed from Monday to Friday, 7:00 to 5:30. Statutory holidays are ignored.

## Drive times

Speed is the posted limit multiplied by a road-class factor. The factor absorbs junctions, turns and hills.

| Road class | Default limit, urban / rural (km/h) | Share of limit achieved |
|---|---:|---:|
| Motorway | 100 / 100 | 100% |
| Trunk | 90 / 90 | 100% |
| Primary, secondary | 50 / 80 | 90% |
| Tertiary | 50 / 70 | 85% |
| Unclassified | 50 / 60 | 75% |
| Residential | 50 / 50 | 70% |

- Defaults apply only where OpenStreetMap has no limit. Ramps without one use at most 60 km/h.
- One-way streets are respected. Turn restrictions are not.
- The stretch from the road to the address point is driven at 20 km/h.
- Hospital drives use general traffic, 15% slower than emergency running speed, without congestion.

These speeds and factors were set before the comparison with HRFE's figures and never changed afterwards. One thing did change: an early version also added a delay at traffic signals. It was removed because OpenStreetMap records signals unevenly, and the final figures are without it.

## Population

Each census block's residents are shared equally among the civic addresses inside it. Sixteen blocks with 247 residents and no address keep Statistics Canada's representative point. Seniors use the 65+ share of the surrounding dissemination area.

Addresses are grouped into hexagons about 200 m from centre to corner. A hexagon's drive time is the average over its residents. Results by hexagon and by individual address differ by 0.2 percentage points or less.

## Urban and rural

Urban means at least 100 people per km², HRM's threshold, applied here to dissemination areas. HRFE applies it to its own planning zones, so some edges will differ.

## Trial stations

The browser runs Dijkstra's algorithm on a simplified road graph of about 13,000 junctions. Compared with the full model at all 52 station sites, the median difference is 8 seconds and the 90th percentile is 39 seconds.

## Limitations

- **Rural times are optimistic.** The model's 90th-percentile rural drive is 9:47. HRFE measured 11:35.
- **Every station is assumed ready.** Crews already on a call are not modelled.
- **Volunteer turnout varies.** Six minutes is a target. Weekday volunteers may be at work.
- **First arrival is not a full response.** Council also targets 14 firefighters within 11 minutes in urban areas for structure fires.
- **No congestion, weather or road work.** Single-bridge closures would cost more than shown because traffic would shift to the other bridge.
- **Population is from 2021.**
- **Demand is not weighted.** The next-station ranking counts residents, not calls. HRFE also considers call volume, cost and volunteer strength.

## Sensitivity

All drive speeds 15% slower or 15% faster:

| Result | Slower | As shown | Faster |
|---|---:|---:|---:|
| Within 8 minutes, weekday daytime | 67.4% | 74.7% | 80.1% |
| Within 8 minutes, nights and weekends | 64.8% | 71.4% | 76.2% |
| Residents who wait longer after hours | 36,340 | 36,788 | 37,040 |
| 14 Dec crew move, reached sooner | 10,217 | 10,206 | 10,186 |
| 14 Dec crew move, reached later | 12,350 | 12,780 | 12,823 |

Coverage percentages depend on speed. The staffing findings barely move.
