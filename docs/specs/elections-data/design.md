# Elections data: design

**Status:** In progress
**Created:** 2026-12-01
**Updated:** 2026-12-07

## What it is

Two jobs fill Postgres, and the report export writes `elections.json` for the `/elections` page.
One job reads Census population estimates.
The other reads the City Clerk's results sheets, 2015 to 2026.
The JSON has the shape of `ElectionsFile` in `frontend/web/lib/elections/types.ts`, so the page can swap its typed module for a fetch of the file.

## Data flow

```
www2.census.gov sub-est2020int.csv, sub-est2025.csv ─► census_population ─► population_estimates ┐
lebanonnh.gov year pages ─► Google Sheet CSVs ─► clerk_results ─► elections, election_sheets,   ├► report-gen ─► elections.json
                                                  election_turnout, election_races/results ────┘
tools/report-gen/data/wards.json (checked in) ─────────────────────────────────────────────────┘
```

## Census population

- The job reads two files on www2.census.gov: `sub-est2020int.csv` (2010 to 2019, intercensal, revised to agree with the 2020 census) and `sub-est2025.csv` (2020 to 2025, vintage 2025).
  Together they are one series on the 2020 base.
- The intercensal file's 2020 column is the census count and is not read, so the 2020 figure is the vintage 2025 estimate.
- A row is picked by summary level and codes, never by name.
  A city is listed as a place (162), as a place part of a county (157) and as a county subdivision (061), and other states have a Lebanon.
  Lebanon, Grafton County and New Hampshire come from the place, county and state rows, and Hanover and Claremont from the subdivision and place rows.
- Each row keeps its `vintage` and `estimates_base`, so a later vintage on a new base cannot be mixed into the series by mistake.
  The export reads the 2020 base only, and takes the newest vintage when two give the same year.
- The files are Latin-1.
- The API at api.census.gov is not used yet.
  It has no place-level estimates after vintage 2019 and needs a key, so it has nothing to add here.
  It comes later with the ACS voting-age data, adults 18 and over and citizen voting-age population, when it has something to export.
- The DAG runs on 1 June, after the Census releases city estimates in May.
  A new vintage is one new entry in `CSV_SOURCES`.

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
The hash is written in that same transaction, so a failed save or parse leaves the old rows and the old hash, and the next run tries the sheet again.
A parse that finds no races and no turnout is an error, never an empty replace.
A sheet that fails is logged, the rest go on, and the job exits 1.
A year page that lists no sheet links also counts as a failure.
Races have no stable key, and a corrected sheet can drop one, so replace is simpler than a per-row upsert.
`elections` and `election_sheets` are upserted.

## Export

`report-gen` writes `elections.json` beside the existing files, in its own `elections` module with its queries in `src/elections_sql/`.
That folder is separate because `public_rules.rs` requires every query in `src/sql/` to read a police public view.
Turnout is the `total` group.
An election with no three-ward checklist and ballot counts, or with a zero checklist, is written with `missing` and the reason, as the page does today.
Every election carries its `races` and `questions`, with no candidate's party.
A primary race carries its `ballot`, the party, and other races leave it out.
A state election's votes are Lebanon's only, and the officials are built from city races only.
A race's candidates carry null for a ward the race was not on, which the page must read as not on the ballot, not as 0 votes.
A question's `threshold` is read from its heading ("requires majority vote" is 0.5, "3/5" is 0.6) and is null when the heading says nothing, as it does for charter amendments.
The wording of a question is not in the sheets, so `text` is null.
Turnout comes from the first sheet of the day with all six counts: a sheet that is not a school sheet first, then the school sheet.
So March 2024 shows the municipal 908 ballots, not the school sheet's 909, and the 2018 primary takes its counts from the one sheet that has them.
If a final sheet is posted at a new link beside the preliminary one with the same label, only the final one is used, so the votes are not counted twice.
A workbook link with no `gid` opens its first tab, which is also what its CSV returns.
`elections.json` has `races` and `questions` that `types.ts` does not describe yet, so the type follows with the page change.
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
  `clerk_results` takes the new `elections` advisory lock, so two runs cannot replace the same sheet at once.
  Neither job needs a secret.

## Decisions

- **Plain scripts, not Scrapy.** The Census job has a key and a CSV, and the sheets are a list of CSV URLs with no crawl.
  The raw archive is called directly, as the budget downloader does.
- **One parser for every layout.** Rejected: a parser per year, which is about 12 files for one shape.
- **Static ward shapes.** Rejected: a TIGERweb job.

## Officials

`elections.json` gets an optional `officials` block: who holds each elected seat now, and how they got it.
It serves "Elected officials are fair subjects for pages about their public record" and "Every figure names its source, links to it and says how it was counted".
It strains nothing: appointed boards stay out, as the vision leaves them undecided.

- **Bodies.** City Council, School Board, Library Board of Trustees, and "Ward officers" (ward moderators, ward clerks, supervisors of the checklist).
  The School District moderator, clerk and treasurer are not listed.
- **Office table.** The sheets spell an office many ways ("Councilors At-Large", "Ward 1 Sup. Of Checklist").
  One table in `tools/report-gen/src/officials.rs` maps a spelling to a body and a seat, and an office it does not know is not an official.
- **Term.** `term_ends` is the election's year plus the years in the race's term text, in the election's month.
  A race with no term text is not listed, since the end is not known.
- **Winners.** The rule the page's `summarizeRace` used moved into the export, so the page and the officials cannot disagree.
  The top `seats` named candidates win, except those tied with the first one out.
  The unnamed write-in row cannot win.
  A seat with no named winner is `write-in` with no holder when write-ins got votes, and is not listed otherwise, since the sheet cannot say it is vacant.
  A tie for the last seat lists no one for it.
- **One holder per seat.** An office table gives each seat a size: a ward has one moderator, one clerk and three supervisors of the checklist, and two ward council seats, with three at large, nine on the School Board and seven trustees.
  - A one-seat office has the winner of the newest election, whatever the term end.
  - Otherwise a newer race for the same term end replaces an older one that filled no more seats.
    Seats that end in different years, such as ward councilors elected in alternate years, all stay.
  - If a seat still has more holders than its size, a newer race with fewer seats replaces the older races' unnamed write-in holders first.
  - If it is still over, every winner is shown and the newer ones carry a `note`: "Elected in 2026 to refill one seat. The clerk's results don't say whose."
    The sheet does not say which holder a later race replaced, so the export does not guess.
  - The block also lists each seat's size as `seat_sizes`, which the page does not read.
    `check-export` prints a warning, and publishing goes on, when a seat lists more holders than its size.
- **Current.** A winner is listed through the election day that ends the term, the second Tuesday of March, since the new results are not in the database until after it.
- **Race link.** Each elected official carries its race: date, office, margin, whether it was uncontested, and `position`, the 1-based place among the races with the same office in that election.
  `position` is left out for the first, so the page's "-2" anchors land.
- **Deferred.** The council page's roster (roles such as Mayor, who resigned, who was appointed), a hand-kept overrides file and a roster check in `check-export` are not built here.
  The city council is separate work and comes back as its own feature, kept on the branch `feat/council-roster`.
  Until then the block has no roles, appointments, resignations or vacancies: `role` and `since` are left out, `note` only says a race refilled a seat, and `how` is `elected` or `write-in`, as the page's schema allows.
  `check-export` checks the block's shape when it is there and does not require it.

## Ballot questions

The sheets give the votes and not the wording.
The wording comes from the city's sample ballots, 2020 to 2026, which the city posts on its year pages.
It serves "Summarizing writes plain prose about a record, such as a ballot question; the original wording comes first, and the summary is labeled as AI-written and unverified".

```
year pages ─► sample_ballots ─► ballot_documents (text per page, raw PDF in the archive)
                                        │
                      ballot-questions (AI, by hand) ─► ballot_questions (text, ai_summary, ...)
                                                                 │
                         election_races (questions) ─────────────┴─► report-gen ─► question fields
```

- **Discovery.** `sample_ballots` reads the year pages, keeps links to `/DocumentCenter/View/<id>` whose text says "ballot", and reads school, city (or municipal) or state from the text.
  A ballot of another kind is a failure, never filed as a city ballot.
  The 2018 state ballot image (id 8033) is archived and has no text.
  Every download goes in the raw archive.
- **Archive first.** Each download is archived as it arrived before it is parsed, so a PDF pypdf cannot read is kept.
  A response that is not a PDF, from a link that gave one, is a failure and leaves the saved pages as they were.
- **Text.** pypdf, one text per page.
  A page under 200 characters is logged as having no text layer.
  A document with no text on any page is not sent to the AI.
  There is no OCR tool in the repo, so those pages wait for a decision.
- **Extraction.** `uv run ballot-questions` is built like `normalize`: a versioned prompt, answers stored with their provenance, reuse on the same text and prompt version, and a refusal to run when `ANTHROPIC_API_KEY` is set.
  The AI splits one document into questions, and writes two sentences for each.
  It writes no title: the ballot's own heading is the only title a question has.
  Wording that stops before the question's printed threshold, recommendation or effective date is discarded.
  The prompt says what is data, and the backend has no tools.
- **Verbatim guard.** A question's `text` must be a substring of the page text, compared with whitespace collapsed.
  An answer that fails is discarded, and its question is not stored.
  The summary is the AI's, so only the wording is guarded.
- **Evals.** `uv run ai-eval ballot-questions` scores the prompt on a small labeled set in `scripts/evals/cases/ballot_questions/`: the 2025 and 2026 school ballots and the 2026 city questions page, public text with the candidate names left out.
  Each label has the number, the wording, the threshold and the board's votes.
  A run passes when every labeled question is found with nearly all of its wording, none extra, and the fields agree.
  Each case runs three times and passes on two; see `docs/specs/ai-evals/design.md`.
  A prompt or model change runs it before it is used, as the vision asks.
  The score covers the number, the wording, the threshold and the recommendation, not summaries, which are prose.
- **Reads.** A ballot's read is recorded with the text and prompt it was read on, so a ballot with no questions is not asked again until its text or the prompt changes, or `--redo`.
  A read that finds fewer questions than are stored, or whose answers were all discarded, changes nothing and is not recorded, so a bad run cannot shrink what is published and is asked again.
  The text is taken once before the call, so text saved during it is read on the next run.
- **No review gate.** Summaries publish labeled as AI-written and unverified, and only beside the original wording.
  The export drops them when the question has no text.
- **Fields.** Rules first, as the vision asks: code reads the threshold ("(Majority vote required)", "(3/5 vote required)") and the board's recommendation from the wording, and the AI does not.
  The AI gives `effective` and `cost` as phrases of the ballot, and a figure or phrase that is not a substring of the wording is dropped.
  `threshold_source` is `ballot` for the ballot's, and `sheet` when only the sheet's heading says.
  `source` is the ballot's URL and the page where the wording starts.
- **Matching.** A sheet question matches a ballot question of the same year and body, for the year's first city election only.
  - By number, when the sheet's heading has one ("ARTICLE 2" is 2) and its words are in the wording.
  - Then by the heading's own words, leaving out "ballot" and "question", when exactly one ballot question has them all: "Ballot Question: KENO" matches the Keno question.
  - Then by order among the rest, when both sides have the same count and the heading's words are in the wording.
  Anything else stays unmatched and shows no wording.
  A year and body with two ballots match nothing.
- **State questions.** A question on a state general election's sheet is `body: "state"`.
  Its votes are Lebanon's only.
  No state ballot text is read yet.
- **2015 to 2019.** No ballots survive on the city's site, so those questions export with no wording.

## Open questions

- 2020 to 2024 scans: a few pages have no text layer (2022 city, 2024 school, and one school page in 2022).
  The AI could read the page images, which needs the maintainer's approval.
- State question wording: no source is chosen.
