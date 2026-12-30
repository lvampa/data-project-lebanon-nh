# Property records: design

**Status:** Approved
**Created:** 2026-11-18
**Updated:** 2026-12-26

## What it is

The town's assessor publishes every parcel on VGSI.
We crawl it monthly, keep every page in the raw archive, and build the `properties` and `property_sales` tables from the archive.
Properties are the hub that other sources join to: police log locations today, building permits and other town records later.

## Data flow

```
crawl (monthly)  VGSI letters -> streets -> parcels -> raw_sources (MongoDB)
                 records one crawl_runs row: started_at, finished_at, pages
build            newest archived page per parcel seen in the latest finished crawl
                 -> parse -> quality checks -> replace properties + property_sales in one transaction
llc lookup       distinct owners matching the business pattern -> llcs -> NH Secretary of State
export           public_properties, public_property_values, public_property_sales -> properties/
```

The crawl fetches and archives only.
It parses nothing and writes no property rows, so a parser bug never needs a recrawl.

`build` is the only writer of `properties` and `property_sales`.
It reads the archive locally, so a full build takes about a minute, and the operator runs it again after any parser fix.

## Key decisions

- **Extract and transform are separate steps.**
  Rejected: parsing during the crawl with a replay command as a second writer.
  Two writers needed a clock swap, a grace window and a skip for newer rows to avoid overwriting each other.
- **Full rebuild, not upserts.**
  The town has a few thousand parcels, so truncate and insert in one transaction is fast and always correct.
  Readers never see half a build.
- **Build from the latest crawl only.**
  A parcel the town merged or split drops out on the next build.
- **The parcel key is the MBLU (map, block, lot).**
  It is the town's own identifier and the one other town records use, such as building permits.
  `vgsi_pid` is kept only to fetch the page, since VGSI can renumber it.
  Joins between tables still use the surrogate `id`; joins to other sources use `mblu`.
- **Lineage on every row.**
  Each row records `crawl_run_id` and `fetched_at`, the time the archive last saw its page.
- **Quality checks gate the build.**
  The first real crawl stored 161 parcels on A streets only, with 9 empty fields and no sales, and reported success.
  The build now fails and keeps the old tables when a check fails.
- **The LLC job finds its own work.**
  It selects distinct owners matching the business pattern from `properties`.
  The crawl no longer queues LLCs, and `property_llcs` is dropped; an LLC joins to its parcels on the normalized owner name.
- **Value history is not a separate table.**
  Each parcel page carries its own assessment history, stored as `value_history` JSON.
- **Publish through a view.**
  We collect every field on the page.
  The export reads `public_properties`, a view that lists the published columns, so a new raw column never reaches the site by accident.

## Quality checks

The build fails, logs an error and exits non-zero when any of these is true.

| Check | Fails when |
|---|---|
| Parcel count | Below the floor on the first build, or more than 10% away from the current table |
| Core fields | `location`, `owner`, `mblu` or `assessed_total` is empty on more than 5% of parcels |
| Key | Two parcels share an `mblu` |
| Sales | Fewer than half of parcels have a sale |

The thresholds are constants in one place, to be tuned after the first full build.

## Schedule

Airflow runs the crawl monthly, then the build.
Assessments change once a year, so sales lag by at most a month.
The LLC lookup runs daily on its own, 5 owners a run, to keep the load on the state site low.
A run with nothing pending exits without opening a browser.

## Export

`report-gen` writes a `properties/` folder, in the shapes of the zod schemas in `frontend/shared/lib/schemas.ts`.
It reads four views and no table.

| File | From |
|---|---|
| `index.json` | `public_properties`: MBLU, address, land use, assessed total |
| `<mblu>.json`, one per parcel | `public_properties`, `public_property_values` (assessment totals by year), `public_property_sales` |
| `summary.json` | the same rows, counted in `property_summary.rs`, and `public_tax_rates` |
| `owners.json` | the same rows, grouped by owner in `property_summary.rs` |
| `zones.json` | nothing yet: `stub: true` and an empty list, which the page fetches |

A parcel's file name is its MBLU with each `/` turned into `-`.
A parcel with no address, assessed total or assessment year is left out of the index and the folder, and the export prints how many.
`properties.json` is gone, since nothing reads it, and the export deletes a leftover copy, because it held street mailing addresses and `aws s3 sync --delete` keeps a file that is still on disk.
`check-export` fails on any top-level file it does not expect.
The summary is built before `properties/` is emptied, so a figure that cannot be worked out stops the export and leaves the last good folder.
A test in `report-gen` writes the export for a made-up town and compares it with `tools/report-gen/tests/export-fixture/`, and a frontend test parses those files with the zod schemas.

- **The mailing address is whether it is in Lebanon, and the state.**
  `public_properties` reads the two capital letters and the ZIP at the end of `owner_address`.
  The state is those letters, or empty when the pattern is not there, as with a foreign or malformed address.
  The ZIP is exactly five digits, with an optional dash and four more.
  The address is in town when the ZIP is 03766 (Lebanon), 03784 (West Lebanon) or 03756, which is Lebanon's ZIP for Dartmouth-Hitchcock Medical Center.
  Both fields are empty when there is no address or its end does not match, and the export then writes no mailing block for the parcel, so the page says nothing about where the mail goes.
  No town or street is published, because a town cut out of free text could not be made to fail closed.
  The parcel page only needs to answer "is the owner local?".
  `check-export` fails on a mailing block that holds anything else.
- **Sales publish without the seller or buyer.**
  `public_property_sales` has the date, price and book and page, and no owner, certificate or instrument.
- **Blocks with no source are left out of a parcel's file.**
  Permits, flood, board mentions and owner company are optional in the schema.
  A stub with no rows would say "No permits" or "Not in a flood area", which nothing has checked.
- **A sale counts as a market sale at $100 or more.**
  Under that is a transfer, as the parcel page shows it.
  The assessor's instrument codes would tell arm's-length sales apart, and are not used yet.
- **Fairness** is the assessed value over the sale price for single-family sales from October to the next September, ending in the revaluation year, in percent.
  The assessed value is the one the revaluation set, read from the parcel's value history, so a later year's assessment does not move it.
  That is the page's "year before the revaluation", and the period in the schema's example.
  Bands are 10 points wide, and a ratio of 200 or more falls in the top band.
- **A deed that sold several parcels is left out of the sales and fairness figures.**
  One price for the lot says nothing about any one parcel.
  The parcel's own page still lists the sale.
- **Median home** is the median assessed single-family home in the newest assessment year, and the median the same homes had the year before.
- **Owner kind** comes from the name: government, institution, then company.
  The words are chosen so a surname does not match: "CO" counts only as "& CO" or a last word, and a church needs a word like "CHURCH OF" or a denomination.
  A name that matches nothing has no kind, so a miss hides a company and never names a person.
  A street in a name, such as "School St", is dropped first, so it gives no kind.
  A trust is a company only with an entity suffix, such as LLC, Inc, Corp, LP, Ltd, Bank or a final "Co".
  A trust without one may be a family holding a house, so unless it is government or an institution it has no kind.
  `owners.json` lists every owner with a kind, the most parcels first, each with its parcel count, total and average assessed value, and a `parcel_list` of MBLU, address and assessed value, largest first.
  `summary.json` has the 10 owners with the most parcels, without the parcel lists.
- **Tax rates come from a table, `tax_rates`, one row per tax year.**
  `uv run tax-rates` loads `scripts/ingest/tax_rates.csv` by hand, as an upsert on the year, and the export reads `public_tax_rates`.
  The seed is the City of Lebanon's tax rate history table, at the assessor's General Assessing Information page, which is the source on every row.
  The state's Department of Revenue Administration PDFs also publish these rates, but its site refuses automated requests, so they were not read.
  The seed checks that the four parts add up to the total.
  A year is added by adding a row.
  An empty table exports `tax_rates: []`.
- **The revaluation year is a constant** in `property_summary.rs`, 2025.
  It comes from the assessor and changes about every five years.
- **Mailing in town** is the same flag, counted over the parcels that have a mailing address.
- **Land use** folds the assessor's description into Single-family, Condominium, Multi-family, Commercial and industrial and Vacant land, by words in it.
  Anything else is Other, and its share is worth a look after each export.
- **Who the new fields could hurt.**
  The pages show what the assessor already publishes, and the fields below say more about a home or its owner than the index does.
  The export holds back what it can.
  - `co_owner` names a second private person, so it shows only on the parcel's own page, which is found by address and is not indexed by owner.
  - A sale's price and book and page show a neighbor what a household paid.
    The seller and buyer are not published, and a deed that sold several parcels is left out of the figures.
  - Bedrooms, bathrooms and features describe a home's inside.
    They are what the assessor's card lists.
  - The mailing address is an in-town flag and a state only.
  The vision lines this serves: "the places map shows what is on each parcel: owner, value, tax, sales, zoning and permits", "properties are found by address, not by owner", and the public views rule.
  The line it strains is "private people are not fair subjects": a parcel page names its owner, which the vision allows by address only.
  The export does not put an owner beside police data.
  The owner lists hold companies, institutions and governments only.
- `check-export` expects `index.json`, `summary.json`, `owners.json` and `zones.json`, a file for every parcel in the index, a kind on every listed owner, and a mailing of only an in-town flag and a state.
  Files under `properties/` are not scanned for police text, since a parcel's address may be the same text as a flagged location.

## House price index

`scripts/scrape/fhfa_hpi.py` reads FHFA's annual All-Transactions index for the US, New Hampshire, Vermont, Maine and the Lebanon-Claremont area (CBSA 30150) into `house_price_indexes`, monthly by the `fhfa_hpi` DAG.
`summary.json` carries it as `price_index`, beside `sales_through`, the day of the latest recorded sale, so the page can label the part year.
The vision line this serves: "Every figure names its source, links to it and says how it was counted."

- **The index, not other medians**, since it is public domain, covers every start year from 2000, and measures the area, the states and the country the same way.
  Census home values are owner estimates that start too late, and Zillow and Redfin limit reuse.
- **Rollout:** run `uv run python -m scripts.scrape.fhfa_hpi` once after migrating, before the next publish.
  `check-export` fails on an empty table, and the DAG runs only on the 10th.
- **A fetch replaces every row**, and only when all five series were found, since FHFA revises past years.
- **XLSX is read with the standard library.** FHFA has no annual CSV, and three files do not earn a spreadsheet dependency.
- **The credit line** FHFA's terms require is in `frontend/web/lib/properties/source.ts`.

## Open questions

- Which of the assessor's instrument codes are market sales.
