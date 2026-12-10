# City budgets: design

**Status:** Done
**Created:** 2026-06-07
**Updated:** 2026-12-09

## Overview

The steps run on their own and hand off through the database or files.
A Scrapy spider finds the Budget Book and Line Items PDF for each fiscal year and records them in `budget_documents`.
A download script fetches pending PDFs and writes their text to disk with `pypdf`.
The `budget-line-items` command parses one year's line items text in code and upserts `budget_line_items`.
An external Claude Code agent reads capital projects and writes one JSON handoff file.
An import script validates that file and upserts it into `budget_capital_projects`.
Generated files stay out of git.
Only 2026 is published as a single Line Items PDF.
2025 is one PDF per department, 2018 to 2024 are Publitas flipbooks, and 2016 and 2017 are sectioned PDFs.
The parser has only been run on 2026.

## Data flow

```
lebanonnh.gov index page
  -> budget_discovery spider (monthly DAG) -> BudgetDocumentPipeline -> budget_documents
  -> scripts/scrape/download_budget_pdfs.py -> scripts/data/budgets/{year}-{type}.pdf and .txt
     -> budget-line-items {year}                -> budget_line_items
     -> Claude Code agent (outside this repo)   -> budget_data.json
        -> scripts/ingest/import_budget_data.py -> budget_capital_projects
```

- **Discovery:** the spider follows the budget links on the index page, reads the fiscal year from each year page URL, and matches link text to a document type.
  "Line item" is checked before "budget", because "Line Item Budget" contains both words.
  The pipeline validates each item and upserts on `(fiscal_year, document_type)`, updating only `source_url` and `scraped_at`.
- **Schedule:** the `budget_discovery` DAG runs on the 1st of every month, because the publish date varies.
  The pipeline is idempotent, so extra runs cost nothing.
- **Download:** the script handles documents with `text_extracted` false, one at a time, and commits after each.
  A failure stops the run and leaves the rest pending.
- **Line item parser:** a row is a GL number, a description and three amounts (prior year amended, requested, approved).
  The department is the section heading, and the fund comes from the fund code in the GL number.
  Every department must add up to its printed "Total Department" row in all three columns, and every line that starts with a GL number must be accounted for.
  Any mismatch fails the year before anything is written, and so does a column header for a different year than the one asked for.
  A run upserts the year and deletes its rows that are no longer in the file, in one transaction.
  The capital projects page has only two amount columns and no department totals, so its rows are counted and left to the agent.
  A row with three amounts on a page without the prior year header also fails the year, because skipping a row of zeros would not change any total.
  An account printed in two reports is stored once, and fails the year if the two prints differ in any field, the department included.
- **Extraction agent:** it reads the `.txt` files and writes one JSON array, one object per fiscal year, with `capital_projects`.
- **Import:** the script strips an optional Markdown fence, checks that each year entry has an integer `fiscal_year`, and upserts capital projects one year at a time.
  It rejects a file that carries `line_items`, so an old agent prompt cannot overwrite parsed rows.

## Data model

- `budget_documents`: unique on `(fiscal_year, document_type)`, with `source_url`, `text_extracted` and `scraped_at`.
- `budget_line_items`: unique on `(fiscal_year, gl_number)`, with fund code and name, department, description, and three amounts (prior year amended, requested, approved).
- `budget_capital_projects`: unique on `(fiscal_year, gl_number)`, with project name, fund and two amounts.
- GL numbers look like `FFFF-GGGG-SSSS-TTTT-CCCC`, sometimes with a sixth group; the first four digits are the fund code (1100 General Fund, 2108 Solid Waste, 2110 Water, 2115 Wastewater, 2120 Airport, 1455 to 1477 capital and airport projects, 2147 Properties Revolving Fund, 2200 Downtown Lebanon, 2210 Airport Technology Park).
  The text gives no name for funds 2135 and 2142, so they are stored by number.
  A fund code not listed here logs a warning and is named by number, or by its page title when that title ends in "FUND".
- Department totals come from a `GROUP BY` query, not a table.

## Failure handling

- A year page with no fiscal year in its URL, or a link that matches no document type, is skipped with a warning.
- A missing handoff file stops the import with a message to run the agent first; bad JSON stops it before any write.
- A capital project missing a required key, or any `line_items`, stops the import before any write.

## Decisions

- **Separate discovery, download, extraction and import.**
  Each step can be re-run alone, and the AI step stays outside the codebase.
  Rejected: one end-to-end job, because a bad extraction would force a fresh download.
- **Line items parsed in code.**
  The rows have a fixed shape and the printed totals prove the result.
  This follows the vision line "Fixed rules go first, and AI sees only what the rules cannot settle."
- **File handoff to an external agent for capital projects.**
  It matches incident type categorization and keeps the agent on a subscription plan instead of the billed API.
- **No URL queue.**
  About 20 PDFs do not justify the queue the police log spiders use.
- **Department totals by query.**
  A totals table would duplicate what a `GROUP BY` returns.
- **Shared data directory.**
  The handoff scripts all use `scripts/data/`, so the files line up and stay covered by `.gitignore`.
  `scripts/tests/test_data_paths.py` guards this.
- **Light import validation.**
  Only `fiscal_year` is checked.
  Rejected: validating GL number patterns and amount types, which the database already enforces.
- **Tax mill rate deferred.**
  The text only mentions percentage changes; the real rate needs the NH Department of Revenue Administration or the cover page.

## Open questions

- When a PDF's URL changes, the pipeline updates `source_url` but keeps `text_extracted` true, so the new file is never fetched.
  Resetting `text_extracted` on a URL change would fix it.
