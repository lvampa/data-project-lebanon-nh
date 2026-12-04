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
  names_person, names_person_set_by   -- 'rule' | 'ai' | 'person'
  privacy_hold, privacy_released_at
  created_at, updated_at

location_spellings
  id, raw_address UNIQUE
  location_id FK locations NULL  -- NULL while waiting for an answer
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
- **A flag only gets stricter unless a person changes it.**
  A rule or AI answer that joins an existing location can set `names_person` but never clear it.
  A person's edit sets it either way, and after that no job changes it to false.
  So any spelling that says a place names a person flags the place.
  Rejected: the latest answer wins, which lets one clean spelling publish a flagged one.
- **A hold belongs to the location.**
  `privacy-holds mark` and `handled` work on locations, and a release covers every spelling.
  A spelling that moves to a new name lands on a location with no release, and `mark` judges it at the next deploy.
  The deploy script runs `mark` before every export, which this relies on.
- **A rule or AI answer that joins an existing location changes only the spelling and, at most, sets the flag.**
  Name, kind, street and pin stay as they are.
  A spelling whose answer disagrees on kind or street is marked `needs_review`.
- **A redo that renames a spelling on a hand-placed or researched pin does not move it.**
  The flag can still be set, and the spelling is marked for review.
- **A street's public name is the location whose key equals the street.**
  This replaces the count of calls per spelling inside the view, which is slow and can differ from the pin report-gen picks.
  On dev, 273 of 279 streets with a usable bare row have one under that key.
  The rest get no public name for their flagged locations, which fails closed.
  Nothing is guessed for them.
  A flagged, held or unused location names nothing either.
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
A lookup runs only for a location with no pin, so an edit never replaces a pin other spellings share.
`names_person` stays required.
The response says how many spellings the location has, since a pin or flag change reaches all of them.
Deleting a spelling hands the raw text back to AI and leaves the location.

## Failure handling

- A spelling with no location publishes no name and no pin, as an unanswered row does today.
- The migration downgrade recreates the old table empty.

## Testing

- Two spellings of one name, one flagged: the place publishes as its street.
- An AI redo cannot clear a flag, and a person can.
- A hold covers a spelling added after it.
- A renamed held place is held again by `mark`.
- Export totals per category match before and after on the same normalized input, apart from places that were split between pins.

## The reset

Hand-placed and researched pins are written to a file before the reset and put back after it, since no lookup would find them again.
For this reset the file is made from the old table, once, by an untracked script.
`place-sheet keep` does the same for any later reset.
`place-sheet restore` creates a location that is not there yet, can set a flag and never clear it, and exits non-zero unless every pin in the file is on its location.
The operator also lists the names with two pins and the held and released rows from the old table.
Releases are not carried: `privacy-holds mark` holds what is not clearly safe, and the operator releases again after a look.
All of these files hold location text, so they stay in `tmp/`.

The order on a database with old data:
1. Write the pin file and the two lists.
2. `uv run migrate`.
3. `uv run place-sheet restore <file>`.
4. `uv run normalize`, until nothing waits.
5. `uv run geocode`.
6. `uv run privacy-holds mark`, then check the lists.

## Known effect of the flag rule

A bare street is a location too.
One spelling that names a person and is answered with the street alone flags the street itself, so every call on it loses its name and pin.
On dev's current answers this affects 47 streets and about 5,100 entries.
It fails closed, and whether a listed bare street should be exempt is the operator's decision.
