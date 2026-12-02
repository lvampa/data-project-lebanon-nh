# Elections data: design

**Status:** In progress
**Created:** 2026-12-01
**Updated:** 2026-12-01

## What it is

Two jobs fill Postgres, and the report export writes `elections.json` for the `/elections` page.
One job reads Census population estimates.
The other reads the City Clerk's results sheets, 2015 to 2026.
The JSON has the shape of `ElectionsFile` in `frontend/web/lib/elections/types.ts`, so the page can swap its typed module for a fetch of the file.

## Data flow

```
api.census.gov (vintage 2019, 2010 base, key)  ┐
www2.census.gov sub-est2020int.csv, sub-est2025.csv ┴► census_population ─► population_estimates ┐
lebanonnh.gov year pages ─► Google Sheet CSVs ─► clerk_results ─► elections, election_sheets,   ├► report-gen ─► elections.json
                                                  election_turnout, election_races/results ────┘
tools/report-gen/data/wards.json (checked in) ─────────────────────────────────────────────────┘
```

## Census population

- The Census API has no place-level estimates after vintage 2019, so it covers only Lebanon, 2010 to 2019, on the 2010 base.
  Vintage 2025 (2020 to 2025) is only in `sub-est2025.csv` on www2.census.gov, so the job reads that file for it.
  It also reads `sub-est2020int.csv`, the 2010 to 2020 intercensal estimates, which the page uses today for 2010 to 2019.
- Both files list every geography, so one parse keeps the five the page charts: Lebanon, Hanover, Claremont, Grafton County and New Hampshire.
- Each row keeps its `vintage` and `estimates_base`, and the source URL.
  The export writes the series on the 2020 base only (intercensal, then vintage 2025), because a series that crosses a base change shows growth that never happened.
  The 2010-base rows stay in the table and are not exported.
- The key is `CENSUS_API_KEY`, read through `CensusSettings` (pydantic settings, no default, `SecretStr`).
  The job fails before any request when it is missing.
- The Airflow DAG runs on 1 June, after the Census releases city estimates in May.
  A new vintage is one new entry in the source list in `census_population.py`.

## Clerk results

- `clerk_results` fetches the 12 year pages (a list in code), finds each Google Sheet link, swaps `pubhtml` for `pub?...&output=csv`, and fetches the CSV.
  The 2015 pages use the old `spreadsheet/ccc?key=` links, which export from `/spreadsheets/d/<key>/export?format=csv`.
  Each body goes to the raw archive (`election_sheet`), and the parse runs on the text.
- The parser is one pure function, `parse_sheet(text) -> ParsedSheet`, tested on saved CSVs.
  It finds each block by its `Ward 1, Ward 2, Ward 3, Total` header cells, so it handles the single-column sheets, the sheets with a Party column and the side-by-side primaries with one code path.
  It reads the title cell for the date, the kind and PRELIMINARY or FINAL, and keeps footnotes such as "Revised after Recount" as the sheet's note.
- Turnout rows come from three layouts: a labelled row in the ward columns, a party breakdown with a "Total Names on Checklist" row, and a small "Names on Checklist, Ballots Cast" table with one row per ward.
- A race is a header row, its candidate rows, and a seat count from "(2)" in the header.
  Yes and No rows make a ballot question.
  A term in its own cell or in parentheses is kept as text.
- Everything the sheet offers is stored: party, write-ins, every ballot, turnout by party.
  The export decides what is published.

## Data model

- `population_estimates`: `geoid`, `name`, `year`, `population`, `vintage`, `estimates_base`, `source_url`, `scraped_at`. Unique on `(geoid, year, vintage)`.
- `elections`: one row per date, with `kind` (`city`, `primary`, `general`, `presidential`).
- `election_sheets`: one row per CSV, unique on `source_url`. Holds the election, the label, the title text, `status`, `note`, `content_hash` and `scraped_at`.
- `election_turnout`: per sheet, a `measure` (`checklist` or `ballots`), a `grouping` (`total`, or a party) and the three ward counts and the sheet's total.
  A blank cell is NULL, so nothing is invented.
- `election_races` and `election_results`: a race has a `ballot`, an `office`, `seats`, `term` and `kind` (`office` or `question`).
  A result has the candidate text, `party`, `is_write_in` and the ward counts.

A save replaces one sheet's races and turnout inside one transaction, and skips a sheet whose `content_hash` is unchanged.
Races have no stable key, and a corrected sheet can drop one, so replace is simpler than a per-row upsert.
`elections` and `election_sheets` are upserted.

## Export

`report-gen` writes `elections.json` beside the existing files, in its own `elections` module with its queries in `src/elections_sql/`.
That folder is separate because `public_rules.rs` requires every query in `src/sql/` to read a police public view.
Turnout is the `total` group.
An election with no three-ward checklist and ballot counts, or with a zero checklist, is written with `missing` and the reason, as the page does today.
City elections also carry `races` and `questions`, with no party.
State and federal races stay out of the file, as the page design says.
A question's `threshold` is read from its heading ("requires majority vote" is 0.5, "3/5" is 0.6) and is null when the heading says nothing, as it does for charter amendments.
The wording of a question is not in the sheets, so `text` is null.
Turnout comes from the municipal sheet of a day, as the page does today, and from the school sheet only when the municipal one has no counts.
Each election lists its `sources`: the clerk's year page, the sheet's label and when it was fetched.
`check-export` lists the file as expected and checks the three wards and the population years.

## Ward shapes

A checked-in file, `tools/report-gen/data/wards.json`, read with `include_str!`.
The 2020 voting districts do not change until the next redistricting, so a fetch job would run once a decade.
They are the 2020 Census voting districts from TIGERweb, Legislative layer 15, with the three Lebanon wards joined into one outline each.

## Airflow

- `census_population`: `0 6 1 6 *`, one task, timeout 30 minutes.
- `clerk_results`: `0 7 * * 3`, Wednesday, the morning after the Tuesday elections.
  It makes about 55 requests and skips unchanged sheets.
  Both read `CENSUS_API_KEY` or nothing, and `clerk_results` takes the new `elections` advisory lock, so two runs cannot replace the same sheet at once.

## Decisions

- **Plain scripts, not Scrapy.** The Census job has a key and a CSV, and the sheets are a list of CSV URLs with no crawl.
  The raw archive is called directly, as the budget downloader does.
- **One parser for every layout.** Rejected: a parser per year, which is about 12 files for one shape.
- **Static ward shapes.** Rejected: a TIGERweb job.

## Open questions

- Ballot question wording is not in the sheets.
  It would come from the sample ballot PDFs.
