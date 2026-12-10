# Housing supply: design

**Status:** In progress
**Created:** 2026-12-03
**Updated:** 2026-12-10

## What it is

Two jobs store permit and housing data in Postgres.
`nh_housing_supply` reads OPD's CSV into `housing_supply`: every New Hampshire municipality, 2020 to 2025, housing units by structure type and units permitted each year.
`census_permits` reads the Census Building Permits Survey (BPS) into `building_permits`: every place in the Northeast Region, with buildings, units and value for 1, 2, 3-4 and 5+ unit structures.
Nothing reads either table yet.

OPD is the primary source from 2020 on.
BPS is for the history before 2020, back to 2007.

## Vision

Vision lines served: "Keep everything, publish a careful view" (both files are archived whole and nothing reads the tables yet, so a rule decides what publishes at the export), "Every figure names its source, links to it and says how it was counted" and "Data from surrounding towns, New Hampshire, New England and the US comes in, when it can, for perspective".
Both sources are public data from the State's Office of Planning and Development and the Census Bureau, with no login.

Aggregates only: every row is a town or place count of housing units or permits.
No row holds a parcel, an address, an owner or a person, so nothing here can name or locate a private person.
Permits for single parcels, which would join to properties by MBLU, are a separate source and are not read here.

Lines it strains, both decided by the operator:
- "lighter than Lebanon's": BPS rows are stored for every place in the Northeast Region, and OPD rows for every New Hampshire municipality, because the files come whole and the project keeps what a source offers.
  The operator chose to keep it regional.
  The OPD table is about 20,000 rows, and BPS keeps one wide row per place and period.
  What the site publishes, and for which towns, is decided at the export.
- "every job holds its own lock": neither job takes an advisory lock, which is the rule in `postgres/lock.py` (a lock is for a conflict the rows cannot settle).
  Two runs would only upsert the same rows with the same values, and Airflow's `max_active_runs=1` already stops two runs from overlapping.

## Data flow

```
nheconomy.com Housing Data page ─► CSV link ─► CSV ─► raw archive (housing_supply_csv)
                                                 └──► parse_csv ─► housing_supply
```

`scripts/scrape/nh_housing_supply.py` is a plain script, like `census_population`.
The page changes its link each January, so the job reads the page and takes the one `.csv` link.
Zero or several links is an error.

## Reading the CSV

The file has two header rows.
Row 1 names the measure of each column.
Row 2 names a group, once, at the group's first column, and the group runs until the next name: `ACS 2015-2019`, `2022 Permits`, `Total 2024 Built`.
Columns are mapped by group and row 1 label, never by position, because the layout shifts: 2024 adds an `MF` column to both the units and the permits groups.

- Groups are matched by pattern with the year as a capture, so `Total 2026 Built` needs no code change.
- A required group that is missing, or a column with an unknown group or label, raises `HousingHeaderError` with its name.
  For the newest year in the file, every earlier year's built and permits groups must be there too.
- Percentage columns (`percent SF`, `PCT MF`, `pct existing SF`) are skipped, since they derive from the counts.
- The three record-number columns are skipped.
  A municipality is keyed by its 5-digit `cousub` code, which is unique in the state.
- Cells hold `3,949` as well as `3949`, and permits can be negative (a correction), so values are parsed as signed integers.
  A blank cell makes no row.

## Data model, OPD

`housing_supply`, unique on `(cousub, year, measure, structure)`:

| column | meaning |
|---|---|
| `cousub`, `town`, `county`, `region`, `region_name` | the municipality, as the file gives it |
| `year` | the year the figure is for |
| `measure` | `units`, `permits`, `units_permit_method` or `units_acs` |
| `structure` | `total`, `sf`, `2f`, `convert`, `2f_conv`, `3_4`, `5_plus`, `mf`, `mh`, `attached_1_2` or `detached_1` |
| `value` | a signed integer |
| `source_url`, `scraped_at` | the CSV link and the run time |

- `units`: housing units at the end of the year. 2020 is the Census total, split by the ACS shares. Later years are the file's "Total YYYY Built".
- `permits`: units permitted in the year.
- `units_permit_method`: the 2020 total by the permit method, which differs from the Census count (Lebanon 7,364 against 7,201).
- `units_acs`: the ACS 2015-2019 counts, stored with year 2019.
- `mf` from 2024 is the file's own multifamily subtotal.
  It is not additive with the columns it overlaps, so a reader must not add it to them.

Values are upserted, and in the same transaction the rows this file did not produce are deleted, so a revision replaces a figure and a figure a later file blanks goes too.
The delete is scoped to the `(year, measure)` pairs the file has columns for, and to the municipalities it lists.
A year the file no longer carries, such as 2020 once the file starts at 2021, keeps its rows, and so does a municipality the file no longer lists, because the project keeps what it has read.
A file with no figures raises before anything is deleted, and a failed run leaves the table as it was.
All rows share one table because the file is small, about 20,000 rows, and a municipality's name is a few bytes.

## Census Building Permits Survey

Files are in `www2.census.gov/econ/bps/Place/Northeast Region/`: `neYYYYa.txt` annual and `neYYMMc.txt` for one month.
The job reads the directory listing, then loads the annual files from 2007 and the monthly files of the current year.
Monthly files are simple here because they share the annual layout, minus the reported counts.
They are loaded for the current year, and for last year until its annual file is listed in spring, so December's figures are not left out.
A monthly row does not replace the annual one, so a reader of a year takes `month = 0` for a full year, and the months for the months.
The year-to-date files (`y`) are not read, because they repeat the monthly ones.

- Each file has two header rows.
  A column's name is its two header cells joined, and a block of Bldgs, Units and Value columns takes its group name (`5+ units`, `1-unit rep`) from the cell over it.
- The names must equal one of two known layouts exactly: annual (2007 to now) or monthly.
  A missing, extra or renamed column raises `PermitHeaderError`, so a changed file fails the run and is never guessed at.
- **Cutoff: 2007.**
  The annual files 1980 to 2006 come in four other layouts (different MSA, CSA, CBSA and place columns), so they are not loaded.
  The same parser could take them with a layout each.
- `building_permits` is one wide row per place and period, unique on `(year, month, state_code, place_id)`.
  `place_id` is the survey's 6-digit permit-office ID.
  The month is 0 for an annual file.
  Every identifier the file has is kept: county, Census place, FIPS place and FIPS MCD codes, population, CSA, CBSA, footnote, central city, zip, region and division.
  A place in another state with the same name has another `state_code`.
- Buildings and units are stored as integers and value as a bigint, since a large place passes 2 billion dollars in a year.
- Buildings, units and value are stored for each of the four structure types, as `units_5_plus` and so on.
  The `rep_` columns hold the same twelve counts for only what the place reported.
  The plain columns add the Census's estimate for months that were not reported.
  Monthly files have no `rep_` counts, so those columns are null, and they carry a `source_code` where annual files carry `months_reported`.
- Lebanon, NH in 2024 has 34 single-family units and 104 in 5+ buildings, 138 in all.
  It reported 0 months, so those are all estimates.

### Why OPD and BPS differ

Lebanon 2024 is 138 permitted units in BPS and 218 in OPD.
OPD collects permits from each town for its own population estimates, and its file counts conversions as well as new buildings.
BPS counts what places report to the Census, and fills in months a place did not report.
Lebanon reported none, so its BPS figure is an estimate.
The two are kept in separate tables for that reason, and are not summed or merged.
Use OPD from 2020, and BPS only for the years before.

## Raw archive

The OPD CSV goes to Mongo `raw_sources` as source `housing_supply_csv`, and each BPS file as `bps_permits`, each keyed by its URL, as `clerk_results` does.
The Housing Data page is archived as `housing_supply_page` and the BPS directory listing as `bps_directory`, since the job downloads them too.
A Mongo problem is logged and does not stop the Postgres save.

## Airflow

`nh_housing_supply`: `0 6 15 * *`, the 15th of every month, one task.
OPD updates in January and can post late, so a month's wait is the worst case, and reading again is harmless.
`census_permits`: `0 6 20 * *`, monthly rather than yearly, because the Census adds a monthly file about mid-month and the annual file in spring.
About 20 files are read each time.
A file that fails is logged and the rest go on, and the job exits 1.
Like `census_population`, neither needs a secret or an advisory lock, since an upsert is safe to repeat.

## Export, later

Not built.
A `housing.json` would hold, per town, a `units` series by year with the structure split, and a `permits` series by year, from the `units` and `permits` measures only.
Lebanon would read 7,201 units in 2020 and 8,345 in 2025, and 353, 71, 262, 240, 218 permitted units for 2020 to 2024.
Which towns to publish, and whether `mf` shows, is the operator's call.

## Decisions

- **Long rows, not one column per figure.** A new year or a new column needs no migration.
- **Skip percentages.** They can be recomputed and their labels are ambiguous (`PCT PCT`).
- **Two tables.** BPS and OPD measure different things, so they are not one series.
- **Wide BPS rows.** One place and period has 24 counts, and a long layout would make about 3 million rows.
- **No fallback URL.** A stale fixed link would load last year's file without a sign.
