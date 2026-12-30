# Parcel shapes: design

**Status:** In progress
**Created:** 2026-12-30
**Updated:** 2026-12-30

## What it is

A reader will click an owner in the owners table and see that owner's parcels on a map.
The outlines come from the NH Parcel Mosaic (NH DRA, hosted by NH GRANIT).
It joined to 99.0% of parcels when it was checked, directly or through a parent lot.
This is built in three steps: the fetch job, table and views (built), then the export, then the map.

## Vision

Vision lines served: "The project shows who owns Lebanon", "The places map shows what is on each parcel" and "Every figure names its source, links to it and says how it was counted", since the map will credit the mosaic and link to it.

The line it could strain is that a private individual is not named or located.
A unit is drawn by its building's lot only when that lot is not another owner's parcel, so a private person's lot is never drawn as a company's land.

## Data flow

```
parcel-shapes: count query -> GeoJSON pages (pid only) -> raw archive (parcel_mosaic)
  -> pid to MBLU -> merge repeats -> simplify -> checks -> replace parcel_shapes
views:  parcel_shape_matches -> public_parcel_shapes
```

`scripts/scrape/parcel_mosaic.py` fetches, archives, parses, checks and saves in one job.
The fetch is a few requests, so a parser fix is just another run.
The DAG `parcel_shapes` is triggered by `build_properties`, so it runs monthly.
The operator can also run `uv run parcel-shapes`.

## Matching

`parcel_shape_matches` gives each property one of:

| match | meaning | published |
|---|---|---|
| `own` | its own shape | yes |
| `parent` | its map/lot's shape, it has an owner name, and that lot is no parcel or has the same owner | yes |
| `other_owner` | a parent shape exists, but the lot is another owner's parcel, or the unit has no owner name | no |
| `none` | no shape | no |

Owners compare with whitespace collapsed and in upper case, as report-gen's `owner_key` does.
A blank owner name counts as none.
A unit with no owner name, or on a lot parcel with none, is never drawn by the parent's shape.
A parcel's own shape does not depend on its owner.
The rule lives in this one view, which the job's match check and the export both read.

## Checks

Any of these fails the run, and the old table stays:

- The features fetched differ from the layer's count.
- A first load has under 4,000 parcels, or a later one differs from the table by more than 10%.
- `properties` is empty.
- A feature with a readable pid has unreadable geometry.
- Under 90% of parcels match a shape, any parent counted, since this measures the source.

The job holds the `parcel_shapes` advisory lock, so two runs cannot double the requests to GRANIT.

## Decisions

- **Only `pid` and the geometry are requested.** The layer also holds names and street addresses, which the project does not need.
- **jsonb, not PostGIS.** Nothing queries by space yet, and PostGIS is a new tool. Revisit when a feature needs a spatial query.
- **Simplify in our own code, not with shapely.** Douglas-Peucker at about 1 m is short, and shapely would be a new dependency.
- **Store only the simplified shape.** The raw archive keeps every reply at full precision, so a later feature can rebuild from it.
- **Another owner's lot draws nothing.** Drawing it would show someone else's land as the listed owner's holding.
- **The assessor's acres, never an area worked out from a shape.** Shape area is off by more than 20% on about 5% of parcels.

## Export and map, later

The export will write one `properties/owner-shapes.json` for the parcels that `owners.json` lists, read from `public_parcel_shapes`.
`check-export` will fail closed on both the parcel ids and the shape ids.
The map will sit under the owners table, and will not link to police data.
A unit drawn by its building's lot will be outlined only, and the legend will say so.
