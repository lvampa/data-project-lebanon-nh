# Location split: design

**Status:** In progress
**Created:** 2026-12-03
**Updated:** 2026-12-03

## What it is

`address_normalizations` holds one row per raw spelling, but most of its columns describe a place.
This splits it into `locations`, one row per place, and `location_spellings`, one row per raw text.

On dev, 3,283 spellings give 2,207 distinct names, 2,192 ignoring case.
50 names have spellings that disagree on `names_person`, so one place is hidden under one spelling and public under another.
24 names have more than one pin, 22 more than one kind, 138 more than one street, and 33 are held under some spellings only.

## Data flow

```
normalize        raw text ─► location_spellings ─► upsert locations by key
geocode          locations with no point
privacy-holds    locations
public_locations one row per location
public_log_entries  log_entries.location ─► location_spellings ─► public_locations
report-gen       places.sql groups by location_id
```

## Data model

```
locations
  id, key UNIQUE                 -- canonical_address(name)
  name, kind, street
  lat, lng, coordinate_precision, geocoded_via, osm_ref, geocode_source_url
  geocode_query, geocode_attempts, snapshot_checked, notes
  names_person, names_person_set_by   -- the place's own name; 'rule' | 'ai' | 'person'
  privacy_hold, privacy_released_at
  created_at, updated_at

location_spellings
  id, raw_address UNIQUE
  location_id FK locations NULL  -- NULL while waiting for an answer
  names_person                   -- this raw text
  source, prompt_version, ai_call_id, needs_review, failed_attempts
  created_at, updated_at
```

`address_normalizations` is dropped.
`privacy_handled_at` becomes `privacy_released_at`, and `privacy_handled_text` goes, because a renamed place is a different row with its own hold.
`place_code` stays on `log_entries`, per entry.
The stored copy took the largest code per spelling and disagreed with 943 of 36,990 entries.
The geocode job reads codes from the entries.

## Key decisions

- **A location is keyed on `canonical_address(name)`.**
  It joins the case variants and two more pairs on dev.
  The first writer's name is the one displayed, until a person types another.
  The one function that joins a name to a location is `postgres.location_store.join_location`, used by normalize, the admin API and the place sheet.
  Rejected: unique on the exact name, which keeps "Main St" and "MAIN ST" apart.
- **A text that names a person hides its own entries, not the place.**
  The spelling's `names_person` takes away the location and pin of the log entries that use that text, and marks the spelling with `needs_review`.
  Those entries stay in the log and the counts.
  The place stays public for every other spelling.
- **"Names a person" means a private individual, such as a resident or a caller.**
  A business or institution named after someone is a place.
  The prompt draws that line, and no rule in code flags a name.
- **A place is flagged only when its own name names a person.**
  The AI answers that apart, as `name_names_person`, and a person states it in an edit.
  A flagged place is hidden everywhere: it publishes only the name of its street.
  Rejected: any flagged spelling flagging the place, which on dev hid 47 whole streets and about 5,100 entries because one text on each named someone.
- **When in doubt, the entry is hidden.**
  A name flagged by the AI flags the spelling too.
  A location that only flagged spellings use is not published and names no street.
  A text with no location publishes nothing.
- **A flag only gets stricter unless a person changes it.**
  A rule or AI answer can set either flag and never clear it.
  A person's edit sets the place's flag either way, and clears a spelling's flag only by saying so.
- **A hold belongs to the location.**
  `privacy-holds mark` and `handled` work on locations, and a release covers every spelling.
  A spelling that moves to a new name lands on a location with no release, and `mark` judges it at the next deploy.
  The deploy script runs `mark` before every export, which this relies on.
- **A rule or AI answer that joins an existing location changes only the spelling and, at most, sets the place's flag.**
  Name, kind, street and pin stay as they are.
  A spelling whose answer disagrees on kind or street is marked `needs_review`.
- **A redo that renames a spelling on a hand-placed or researched pin does not move it.**
  The spelling can still be flagged, and is marked for review.
- **A street's public name is the location whose key equals the street.**
  This replaces the count of calls per spelling inside the view, which is slow and can differ from the pin report-gen picks.
  On dev, 273 of 279 streets with a usable bare row have one under that key.
  The rest get no public name for their flagged locations, which fails closed.
  Nothing is guessed for them.
  A flagged or held location names nothing either, nor does one that only flagged spellings use.
  Rejected: keeping the ranking by call count, since 11 streets would still need it only because of spellings such as a long and a short suffix.
- **Locations with no spelling are kept.**
  A redo that renames and then returns a name finds its pin and its hold again.
  The views and the export reach locations only through spellings, so an orphan is never published.
- **`needs_review` lives on spellings only.**
  It means the name answer needs a look.
  An unplaced location is `lat IS NULL AND geocode_attempts >= 3`.
  The attempts are counted per location, however many spellings it has.
- **The geocode job owns a location only when no person does and an `ai` or `rule` spelling is on it.**
- **Reset, no backfill.**
  Nothing is live.
  The migration creates the tables empty, and normalize, geocode and `privacy-holds mark` run again.

## Admin API

The location list stays one row per spelling and shows its location.
An edit names a location: it moves the spelling to the location with that key, creating it if needed, and writes the typed name, kind, `names_person`, notes and any typed pin to the location.
`spelling_names_person` is optional and is about the raw text: left out, the spelling keeps its flag.
A lookup runs only for a location with no pin, so an edit never replaces a pin other spellings share.
`names_person` stays required.
The response says how many spellings the location has, since a pin or flag change reaches all of them.
Deleting a spelling hands the raw text back to AI and leaves the location.

## Failure handling

- A spelling with no location publishes no name and no pin, as an unanswered row does today.
- The migration downgrade recreates the old table empty.

## The export check

`check-export` fails if an entry whose spelling names a person has a public location, asked of the view, of the place cards and of the pins in `activity.json`.
It also scans the raw text of every flagged spelling, and of every spelling of a flagged place.

## Testing

- On a street and on a named place, one flagged spelling hides only its own entries.
- A place whose own name is flagged publishes as its street under every spelling.
- An AI redo cannot clear either flag, and a person can.
- A hold covers a spelling added after it.
- A renamed held place is held again by `mark`.
- `check-export` fails when a flagged entry is shown at a location.

## The reset

Hand work is written to a file before the reset and put back after it: hand-placed and researched pins, which no lookup would find again, and a person's decisions about spellings.
For this reset the file is made from the old table, once, by an untracked script, which also carries the operator's verdicts on flagged places.
`place-sheet keep` does the same for any later reset.
`place-sheet restore` creates a location that is not there yet, can set a place's flag and never clear it, restores a `human` spelling's flag as the person left it, and exits non-zero unless every pin and decision in the file is in place.
The operator also lists the names with two pins and the held and released rows from the old table.
Releases are not carried: `privacy-holds mark` holds what is not clearly safe, and the operator releases again after a look.
All of these files hold location text, so they stay in `tmp/`.

The order on a database with old data:
1. Write the pin file and the two lists.
2. `uv run migrate`.
3. `uv run place-sheet restore <file>`, before normalize, so the restored spellings are not sent to the AI.
4. `uv run normalize`, until nothing waits.
5. `uv run geocode`.
6. `uv run privacy-holds mark`, then check the lists.

## The prompt

The location prompt is `location-4`: it answers for the raw text and for the clean name apart.
An older answer cannot say whether a place's name names a person, so `check-export` requires version 4.
