# Revised specification

This replaces the original brief. It was revised before the build, then updated where the data changed the plan.

## The question changed

**Original:** How fast can help reach you?
**Now:** Who is on duty when you call, and what changes when they go home?

Halifax does not have one fire coverage map. It has two. Twenty-two stations have a crew around the clock, seven have a crew only on weekdays from 7:00 to 5:30, and 22 rely on volunteers who travel to the station first. A drive-time map treats all 51 as equal and hides the largest difference in the system: about 4.5 minutes of turnout.

HRFE is also changing the network now. Station 50 was scheduled to receive the 24/7 crew from Station 65 on 14 December 2026 (reported 27 Nov 2026; treated as the modelled baseline, not independently confirmed), and West Bedford Station 1 is expected to be staffed in February–March 2027. That gives the scenario tools a real decision to test.

## What changed from the brief

| Brief | Now | Why |
|---|---|---|
| Colour bands at 4, 8 and 12 minutes of driving | Bands at 8, 13 and 17.5 minutes from the 911 call | These are the totals built from HRM council's own targets: urban, rural with a crew, rural with volunteers |
| NFPA 1710 as the reference | HRM targets first, NFPA 1710 in the methods note | NFPA 1710 is written for career departments |
| Population spread evenly over census areas | Census blocks spread over 159,226 civic addresses | Even spreading fails in large rural areas, where the gaps are |
| Isochrone polygons | 9,663 small hexagons, only where people live | Polygons colour empty forest and make coverage look larger than it is |
| Station type shown in a popup | Staffing and time of day drive the whole map | It is the main finding |
| Close a station | Change any station to 24/7, weekday, volunteer or closed | Closing is rarely the real choice; staffing is |
| New-station finder using straight lines, then a fixed list of sites | Real shortest paths from any clicked road, in the browser | A 227 KB road graph makes this possible with no server, in about 5 ms |
| Close a bridge, as a fire scenario | Drive to the QEII from Dartmouth, with either or both bridges closed | Stations on both sides of the harbour make the fire effect negligible |
| Hospital access as one map | Nearest **open** emergency department by time of day | Cobequid closes from midnight to 7 a.m. |

## Added

- A ranking of which station would help most as the next 24/7 conversion.
- A finding about the scorecard: the rural target loosens when volunteers take over, so the share meeting it stays flat while the wait grows.
- A check against HRFE's measured drive times and its own response-zone map.
- A community table, so the results are usable without the map.
- A shareable link for each scenario.

## Cut

| Feature | Reason |
|---|---|
| Ambulance stations | EHS does not publish where ambulances are posted, and they move during the day |
| Flood risk overlay | HRM's region-wide flood layers returned "Token Required". Only two local river studies are open |
| Wildfire risk overlay | The open layer holds two past fire perimeters, not risk |
| Vulnerability score | A blended index is hard to explain. An outline of areas where at least 25% of residents are 65 or older replaces it |
| 14 firefighters within 11 minutes | Needs crew sizes by truck and shift, which are not published |
| Population density layer | Repeats the Transit Explorer and answers no question here |

## Unchanged

The honesty rules, no publishing, a static site with no API keys, the Transit Explorer visual system, Esri dark basemap, page metadata and accessibility requirements.
