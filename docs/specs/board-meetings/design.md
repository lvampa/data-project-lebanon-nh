# Board meetings: design

**Status:** Draft
**Created:** 2026-12-22
**Updated:** 2026-12-22

## What it is

Meetings and documents for every City of Lebanon board, committee and commission, scraped from Govinity, where the city now posts them.
It replaces the CivicClerk Planning Board scraper.
The database keeps every field and the text of every document, names included.
The public site gets what is coming up, how often each board meets, and a link to each meeting on Govinity, and later a short AI summary of each set of minutes.
Minutes, agendas, packages, transcripts and recordings are never republished.

Two slices:
1. The scraper, the tables, the Airflow job, and the meetings export.
2. Minutes summaries with their own eval suite, and the applicant of each application in its own field.

## Vision lines

Serves:
- "makes a Lebanon public record easier to read, keeps the source one click away": every meeting links to its page on Govinity.
- "Scrapers collect every field a source offers, and what to publish is decided at the export": the tables keep the text, and the public views leave it out.
- "The public site reads database views built for it, never the tables, so a rule lives in one place and fails closed": `public_meetings` and `public_meeting_documents`, and later the summaries through the same view.
- "Every figure names its source, links to it and says how it was counted": a board's meeting count is held meetings, cancelled ones left out.
- "Every write is idempotent, every job holds its own lock, and a failed run leaves the data as it was."
- "Running costs stay small": about 1 to 1.5 GB on disk in all; see Disk footprint.
- "Summarizing writes plain prose about a record ... labeled as AI-written and unverified" (slice 2).

Strains:
- "Every page the project downloads is archived as it arrived": agenda packages and other attachments are downloaded, read and discarded, with their hash, size and text kept, so a laptop does not carry 10 GB or more of plans and photos. The source stays on Govinity.
- "Working around a block, such as with a stealth browser ... the maintainer decides before it is built": the portal API refuses script clients (Cloudflare 1010), and a plain Playwright context passes, as with CivicClerk. The operator decided on 2026-12-22 to use the portal API this way, slowly, with no login.
- "Private people are not fair subjects: ... members of the public at meetings": the database stores their names in document and transcript text, and slice 2 stores private applicants in a field. Only the admin and the private API read them.
- "the original wording comes first" in a summary: the minutes are not republished, so the link to them comes first instead.
- "Whether appointed officials ... get pages ... until it is, they don't": no per-member page or attendance figure; summaries can name members.

## Source

- The portal calls a public JSON API at api-public.govinity.com with no login or token.
- The listing, `POST /governments/lebanonnh/meetings/search`, gives every meeting with its boards and each document's `updatedAt`, in pages of 100: about 20 pages for 1,928 meetings since 2020-09-28.
- The detail, `GET /governments/lebanonnh/meetings/{id}`, gives the documents with signed download URLs that expire within about 12 hours.
- The boards endpoint lists only current boards, so boards come from meetings.
- No robots.txt and no visitor terms; the operator has read what there is and approved the source.
- A sample Planning Board meeting has a 29 MB, 111-page package with 76 pages of photos and plans and about 83 KB of text, 9 pages of minutes (25 KB of text), and a 120 KB transcript.

## Data flow

```
govinity_meetings (nightly, `meetings` lock, PoliteRequests: >= 5 s apart, cap 600)
  Playwright: load the portal page for cookies, then use context.request
  -> every listing page  -> RawArchive govinity_listing
                         -> upsert boards, meetings, meeting_boards; one commit
                         -> listing complete? set or clear removed_at
  -> queue: details_fetched_for IS DISTINCT FROM documents_updated_at, newest first
  -> per queued meeting, until the cap:
       GET detail        -> RawArchive govinity_meeting
       per new or changed document, by its kind's handling:
         archive         -> download -> RawArchive govinity_document -> pages -> upsert
         text only       -> download -> pages, SHA-256, size -> upsert; bytes discarded
         link only       -> upsert the detail's fields; nothing downloaded
       set details_fetched_for; commit this meeting
  -> log per board: pages with no text layer; per kind: files, bytes downloaded, bytes archived

report-gen -> public_meetings, public_meeting_documents -> meetings.json -> check-export -> R2

slice 2: minutes pages  -> rules, then AI -> check -> meeting_summaries -> public view
         agenda pages   -> rules, then AI -> meeting_applications       -> admin and private API only
```

The backfill is about 6,750 requests, so at 600 a run it takes about 12 nights.
A daily run after that is the 20 listing pages and a few details and files.
The whole listing is read every run, because 20 requests are cheap and a full read is what finds changed documents on old meetings and removed meetings.

## Data model

**The split follows the raw archive's rule:** raw responses as they arrived go to MongoDB, and parsed rows go to Postgres.

- **MongoDB, through RawArchive:** every listing page and meeting detail as JSON, and the bytes of minutes and agenda outlines.
  That is the audit trail, and it lets a parser fix rebuild the rows without a rescrape.
- **Postgres:** boards, meetings, documents and their page text, and later the summaries and applicants.
  Applicant search, the joins to `llcs` and `properties`, and full-text search over minutes all need SQL, so the text lives here.
- **Neither:** the bytes of packages and other attachments, and recordings.

Handling by document kind is one table in the scraper, so a new kind is a decision, not a fall-through:

| Kind | Download | Bytes in RawArchive | Text in Postgres |
| --- | --- | --- | --- |
| minutes, agenda outline | yes | yes | yes |
| agenda package, other attachment | yes, to a temp file that is deleted after reading | never | yes, with SHA-256, size and page count |
| transcript (.txt, about 120 KB) | yes | no | yes, as one page; never exported |
| recording | never | no | no; a flag and the meeting link |
| a kind not in the table | no, logged | no | no; the detail's fields only |

A package goes to a `tempfile.NamedTemporaryFile` under `$TMPDIR`, is hashed and read page by page, and the file is deleted in a `finally`, so a failed read leaves nothing behind; one package at a time is at most about 30 MB.
Only minutes and outlines reach RawArchive, and they are far under its 15 MB cap, so there is no truncated path.

New tables, made by one migration.
The planning tables stay until the retire task drops them.

```python
class Board(Base):                      # boards
    govinity_board_id: str              # unique
    name: str

class Meeting(Base):                    # meetings
    govinity_meeting_id: str            # unique
    title: str | None
    starts_at: datetime | None          # timestamptz
    location: str | None
    status: str | None                  # as Govinity gives it
    portal_url: str                     # the meeting page on public.govinity.com
    has_recording: bool
    has_transcript: bool
    source: dict                        # JSONB: the listing entry as it arrived
    documents_updated_at: datetime | None   # newest document updatedAt in the listing
    details_fetched_for: datetime | None    # documents_updated_at at the last detail fetch
    details_fetched_at: datetime | None
    removed_at: datetime | None
    scraped_at: datetime

class MeetingBoard(Base):               # meeting_boards, primary key (meeting_id, board_id)
    meeting_id: int                     # FK meetings.id
    board_id: int                       # FK boards.id

class MeetingDocument(Base):            # meeting_documents
    govinity_document_id: str           # unique
    meeting_id: int                     # FK meetings.id
    kind: str | None                    # as Govinity gives it
    file_name: str | None
    content_type: str | None
    govinity_updated_at: datetime | None
    source: dict                        # JSONB: the detail entry, without the signed URL
    pages: list[dict] | None            # JSONB [{"page": 1, "text": "..."}]; "" for no text layer
    page_count: int | None
    pages_without_text: int | None
    sha256: str | None                  # of the bytes downloaded; the archive's hash when archived
    size_bytes: int | None
    archived: bool                      # whether RawArchive holds the bytes
    scraped_at: datetime

class MeetingTextCheck(Base):           # meeting_text_checks
    raw_text: str                       # unique: a distinct title or location
    names_person: bool
    source: str                         # ai or human
    prompt_version: str | None
    ai_call_id: str | None
    checked_at: datetime
```

Ids are text, since Govinity's id format is confirmed only once the first fixture is recorded.
A transcript is stored as one page.
The admin search adds a stored tsvector over `meeting_documents.pages` when it is built, so this migration has none.

## Disk footprint

| Where | What | Estimate |
| --- | --- | --- |
| MongoDB | about 2,900 minutes and outlines at about 250 KB, gzipped a little | 0.5 to 0.8 GB |
| MongoDB | listing and detail JSON, about 1,950 small bodies | under 50 MB |
| Postgres | page text: outlines and minutes about 25 KB each, packages about 50 to 100 KB | 150 to 300 MB |
| Postgres | 212 transcripts at most, about 120 KB each | under 30 MB |
| Postgres | the search tsvector and indexes, once search is built | about the same as the text |
| Temp | one package file, deleted after reading | about 30 MB at a time |

MongoDB comes to about 0.6 to 0.9 GB and Postgres to about 0.4 to 0.7 GB, so about 1 to 1.5 GB in all, against 5 to 15 GB with every package kept.
The backfill still downloads every package once, perhaps 20 to 30 GB over the network across the nights.
Each run logs, per kind, the files, bytes downloaded, bytes stored in MongoDB and in Postgres, and the average file size.
The first capped run's numbers are the check: the operator compares them with this table before the rest of the backfill runs.

## The public filter

The rule is the police one: hide on the public site, keep in the database and the private API.
`report-gen` reads only the two views, and the view decides what is public, so the rule lives in one place:

```sql
public_meetings:          id, govinity_meeting_id, title, starts_at (America/New_York), location,
                          status, portal_url, has_recording, has_transcript, boards (names),
                          listing_document_kinds (the types the listing names, no ids or text)
                          WHERE removed_at IS NULL
public_meeting_documents: meeting_id, kind, govinity_updated_at   -- no pages, no file name
```

Who a published field could hurt, and how the export holds it back:
- A meeting is named by its boards, always.
- Title and location are typed by the clerk, and a site walk can carry a private applicant's name or address.
  Each distinct value goes through the person check the police locations use: the location prompt, gated by the `normalize-location` eval, as a third field of the normalize job (`scripts/normalize/meeting_texts.py`).
  Its answer is kept in `meeting_text_checks` as one flag, `names_person or name_names_person`.
  The view publishes a value only when a check says it names no one, so an unchecked value is null and the page says to see the meeting on Govinity.
  A person's check (`human`) outranks the AI's and is never redone.
  An answer the model was unsure of is stored as naming a person, and a value it cannot answer is kept hidden and asked again up to 3 times.
- Document text, file names and transcripts are never in a view.
- In slice 2, `public_meetings` adds the summary only when its check passed on the current prompt version, and no view reads `meeting_applications`.

Tests that fail closed:
- The `public_rules.rs` test covers the meetings SQL too: a query that names `meetings`, `meeting_documents`, `meeting_summaries` or `meeting_applications` instead of a view fails.
- `check-export` refuses any key in `meetings.json` named like text, pages, a file name, a transcript or an applicant.
- In slice 2, `check-export` scans `meetings.json` for every private applicant's name and address in `meeting_applications`, the way it scans for flagged locations, and fails on any match without printing it.
  A test seeds a private applicant whose name is in a summary and checks the export fails.

## Export

`meetings.json`, from `tools/report-gen/src/meetings.rs` and its SQL files:

```json
{"generated_at": "2026-12-22T06:00:00",
 "boards": [{"name": "Planning Board", "slug": "planning-board",
             "held_by_year": {"2025": 22}, "last_held": "2026-12-08"}],
 "meetings": [{"id": 1, "title": "Regular Meeting", "starts_at": "2026-12-28T18:30:00",
               "boards": ["planning-board"], "location": "City Hall", "status": "Scheduled",
               "url": "https://public.govinity.com/portal/lebanonnh/...",
               "has": ["agenda"]}]}
```

`has` lists which of agenda, minutes, recording and transcript the meeting has, in that order.
The export carries every meeting, not a window: the site is exported by hand, so "the next 14 days" is worked out in the browser.
`check-export` adds `meetings.json` to the expected files and `public.govinity.com` to the allowed link hosts.

## Key decisions

- **One script, the CivicClerk shape.**
  `scripts/scrape/govinity_meetings.py` keeps the pure parse functions apart from the network functions, which take the Playwright request context.
  Rejected: a Scrapy spider, which would need a Playwright download handler, a new dependency.
- **One small `PoliteRequests` wrapper owns the pace and the cap.**
  Every request goes through it, so the 5-second gap and the cap cannot be skipped by a new call site.
  It raises `RequestCapReached` before a request over the cap, and `SourceRefused` on a 403 or 429.
- **Resume from the database, not a cursor.**
  A meeting is done when `details_fetched_for` equals its listing's `documents_updated_at`, and that is set only in the commit that saves its documents.
  So a run stopped by the cap, a crash or a refusal resumes on the next run with nothing to clean up.
  Rejected: a saved page cursor, which would skip a meeting whose documents change after it was passed.
- **Commit per meeting.**
  One bad meeting or a stop late in the backfill keeps everything before it, as the CivicClerk scraper learned.
- **A `meetings` advisory lock.**
  Two runs at once would double the request rate.
- **Keep the bytes only of what is summarized.**
  Minutes and outlines are small, and they are the record slice 2 reads, so RawArchive keeps them.
  Packages are mostly photos and plans that nothing reads; their text, hash and size are enough, and Govinity keeps the file.
  Rejected: archiving packages, which is 5 to 15 GB and over the archive cap; gzip only takes the sample from 29 to 25.9 MB, for 83 KB of text.
  Rejected: GridFS or another store, which is a new tool for files nothing reads.
  Rejected: link only for packages, since their text holds case numbers and Map & Lot values a later slice can use.
- **Pages as JSONB, not one text blob.**
  A summary or a parcel extract can cite a page, and a page with no text layer is visible as empty.
  The page text reuses `page_texts` from `sample_ballots.py`.
- **The signed URL is not stored in Postgres.**
  It expires within a day, so the public link is the meeting page and a refetch goes through the detail.
- **Boards come from meetings, in their own table.**
  A meeting can belong to more than one board, and counting held meetings per board is a join.
  Rejected: a board name array on the meeting, which makes the count and the board pages string matches.
- **Removed meetings are flagged, never deleted**, and only from a listing whose count matches its total.
- **New tables, then drop the old ones.**
  The rename is in effect a new table with new keys and a rescrape.
  Creating `meetings` first keeps the CivicClerk job running until the Govinity job has run, and the retire task then drops `planning_meetings`, `planning_documents`, the script and the DAG together, with no count comparison.
  The operator does not need the pre-2020 Planning Board meetings CivicClerk may hold (2026-12-22).
  Rejected: renaming in place, which leaves the Planning Board with no working scraper until the new one lands.
- **Applicant search is the search design's work, later.**
  The search design gains `meeting_applications` as an entity type once slice 2 stores it, in the admin and the private API only.

## Slice 2: summaries and applicants

Built after slice 1 ships; its implementation plan is written then.

- **Summaries** follow `ballot_questions.py`: a versioned prompt, `AiBackend`, a check function, provenance on every row, the `normalize` lock, and a stored text hash so unchanged minutes are not read again.
  `meeting_summaries` is keyed on the minutes document.
- **Rules first, failing closed.**
  The check refuses a summary holding a capitalized name that is in the minutes but not on the meeting's allowed list: officials and staff, boards, streets, and company applicants.
  A private applicant is "the applicant", with no address; a company applicant can be named with its property's address.
  Anyone from the public who speaks is "a resident", wherever they live.
  A refused summary is not stored and its id is logged.
- **The eval suite** `meeting-summaries` is gated, with a strict assertion that no run names a private applicant, a speaker or a private applicant's address.
  Cases are real minutes with every name and identifying detail replaced by a placeholder, and the word check runs on them.
- **Applicants** go in `meeting_applications`, one row per application: the applicant as written, person or company, the case number, the property address as written, the subject parcel's Map & Lot, and links to `llcs` and `properties`.
  The rows come from the agenda outline and the package text of the same meeting.
  Case numbers, such as `PB2026-47-SPR`, and "Map & Lot" values are fixed formats, so rules pull them from the pages first, and the Map & Lot joins to `properties.mblu`.
  Only the subject parcel's Map & Lot is kept, not the abutter notification lists, which are an index of private neighbors.
  `LLC_PATTERN` from `scrape_llcs.py` settles company or person, and AI sees only what the rules cannot settle, such as which applicant goes with which case.
  The table is private: the admin and the private API read it, the public views never do, and the search design lists it as a later entity type.
  The admin view of it must not put an applicant beside police calls at the address.

## Failure handling

- The portal page does not load, or the listing fails: the run fails before any write, and Airflow retries once.
- A listing whose count differs from its total: listed meetings are saved, `removed_at` is not touched, and the run exits non-zero.
- A detail or document that fails: that meeting is rolled back and stays queued; the run goes on.
- A 403 or 429: the run stops at once and exits non-zero; Airflow's one retry 5 minutes later stops at the first refusal too.
- A non-PDF, a broken PDF, or a page with no text layer: null or empty text, counted, never repaired.

## Testing

Pure parse functions are tested on recorded listing and detail fixtures, with names and ids replaced by placeholders.
`PoliteRequests` is tested with a fake clock and a fake context: the gap, the cap, and a 429.
The run is tested against the test database with a fake request context and a fake archive: resume after the cap, each kind's handling, a package's temp file deleted after a good and a failed read, a changed document, a removed meeting, a failed download, and a second run that sends only the listing.
The views and the export SQL are tested against the test database: no text column, and an unchecked or flagged title or location is null.

## Open questions

- **Confirm the person check on titles and locations.**
  It replaces a "3 meetings share it" rule (2026-12-22) and adds AI calls on the maintainer's plan: one per batch of distinct titles and locations, a few hundred values for the backfill and a handful a week after.
  Until the normalize job has run on them, every title and location is null on the site.
- **A bare house address in a title.**
  The check flags a name, or a description of a person, so a title or location that is only a house address, such as a site walk at a street number, publishes.
  The operator decides whether to hide every address-like value or accept it.
