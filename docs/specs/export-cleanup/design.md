# Export cleanup: design

**Status:** In progress
**Created:** 2026-12-01
**Updated:** 2026-12-01

## What it is

The police views decide four things in the browser that belong in the export: which roads a pin counts toward, which entries count toward a place, which entries are traffic, and which year the numbers cover.
This moves all four into `report-gen`, and the frontend reads the answers and loses the code that guessed them.
It also stops sending the log's own call type to the public site.
Road totals stay in the browser, because the date, time, kind and officer filters change them.

## Data flow

```
places.sql   each entry gains counts_to_place and is_traffic; each place gains place_total;
             the card's calls lose raw_incident_type
roads.rs     reads the road pins after the query, sets roads[] on each one, builds the roads table
report-gen   addresses.json  + roads, place_total
             activity.json   + roads table (id, name, pin), + place and traffic columns
frontend     adds each kept entry to the roads its pin lists; filters on the two flags
```

## Road membership

`roads.rs` is a port of `roads.ts` and `route.ts`, with the same passes in the same order, so the totals do not move.
It runs on the road pins of the year, in the order `places.sql` returns them, and gives each pin the ids of the roads it counts toward: one for a road or a point on it, two for a crossing.
A place listed on its street counts through the street's pin, so its own `roads` is empty.
The pin's size for ordering is its own entries plus those of the places listed on it, as the map weighs it.
The roads table is in `activity.json`, which the Roads tab already waits for.
It has each road's id, its display name (the spelling of its busiest own pin) and `pin`, the id of that own pin, or null for a road known only from crossings.
"Show on the map" opens `pin` when the filters keep any of its entries, and the busiest kept pin on the road otherwise.
Road ids are slugs of the road key, such as `nh-120` or `main-st`.

The frontend copy of the rule is deleted in the same change: `route.ts` goes, and `roads.ts` keeps only the sum.
The frontend adds each kept pin's count and weeks to every road in its list.
Roads with no kept entries are left out, as before.

Three differences from the browser rule, none of which moves a number:
- The set of known roads comes from the year's pins, not from the pins a filter keeps, so how a spot name reads no longer changes with a filter.
- A road's name and own pin are chosen over the year, not over the filtered counts.
- A road with no pin of its own opens its busiest single pin, not its busiest group of spellings.

### Where the rule lives

Address rules belong in `shared/locations/`, but this one runs on the export's pins, which exist only inside `places.sql`, and `report-gen` is Rust.
So the port sits in `report-gen`, with the route pattern copied from `osm.py`, and its tests use the same names as the frontend tests it replaces.
Rejected: a Python module that writes a table `report-gen` reads, which needs a migration and a job to keep it fresh; and SQL, which cannot keep the order-dependent passes.

## A place's total

`places.sql` marks an entry `counts_to_place` when its pin is a place, the entry is an Incidents or Alarms entry, and the pin is not the police station.
That is every incident at the place from any caller, plus every alarm; traffic, patrols and checks, paperwork and the station stay out.
Each address carries `place_total`, the count of those entries, and it is null for a road and for the station.
`activity.json` gets a `place` column with the same flag, so the Places tab counts the entries the filters keep.
The station is matched by its pin id, a known risk if its address is renamed.
The card's "alarms, false, not counted above" line is already gone from the frontend, and the Places description already says "every alarm, false or not".

## Traffic

`call_is_traffic(incident_type, call_source)` is a new SQL function beside `call_category`.
It is true for the traffic category and for any type starting `MVA` or `Parking`, so a crash or parking problem in a lot counts at the place and shows as traffic too.
`public_log_entries` exposes it as `is_traffic`.
The category stays single, so the kind bar and the sidebar totals still add up.
`activity.json` gets a `traffic` column, and the Traffic filter keeps entries with the flag.
The Roads tab under Traffic keeps only the entries on a road pin, since a lot crash counts at its place, and a place listed on its street would otherwise add it to the street when a pinned place adds it to nothing.

## Raw call type

The one Alembic migration exists for this and for the traffic flag, and both belong in the public views.
The traffic flag needs the log's own type, and the public rule is that no export query reads that text, so the view works out `is_traffic` and then stops exposing the text.
The place flag needs neither, so it stays in `places.sql`.
The migration recreates `public_log_entries` without `raw_incident_type`, and `places.sql` stops selecting it.
A Rust test fails if any query names it.
The tables, the admin app and the future API keep the full text.
The plain names for EMS calls were checked on the dev data: 217 names, none with an age, a sex or a digit that describes a person.

## Date windows

`--since` is optional.
Without it, `report-gen` cuts the export 364 days before the last day an entry on a pin falls on, which is the day the frontend counts its ranges back from.
The last log day, from `log_date` and never later than today, is the first guess; if the entries on a pin end earlier, the places query runs once more from the window that ends there.
An entry reported after the last log day cannot move the window, and a window with no entries on a pin is an error.
Entries are in range by the day they are reported, falling back to the log day, which is how `activity.json` places them, so no entry is counted on a card and dropped from Places.
So the card counts, the Places counts and the activity file all cover the same 365 days.
`scripts/generate_report.sh` stops passing a date.

## Rejected

- Road totals in the export: the filters change them.
- A second category for traffic: the kind bar would stop adding up.
