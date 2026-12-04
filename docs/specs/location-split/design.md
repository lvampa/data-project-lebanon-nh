# Location split: design

**Status:** Draft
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
  The first writer's name is the one displayed.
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
- **Joining an existing location changes only the spelling.**
  Name, kind, street and pin stay as they are.
  A spelling whose answer disagrees on kind or street is marked `needs_review`.
- **A street's public name is the location whose key equals the street.**
  This replaces the count of calls per spelling inside the view, which is slow and can differ from the pin report-gen picks.
  On dev, 273 of 279 streets with a usable bare row have one under that key.
  The rest get no public name for their flagged locations, which fails closed.
  Rejected: keeping the ranking by call count, since 11 streets would still need it only because of spellings such as a long and a short suffix.
- **Locations with no spelling are kept.**
  A redo that renames and then returns a name finds its pin and its hold again.
  The views and the export reach locations only through spellings, so an orphan is never published.
- **`needs_review` lives on spellings only.**
  It means the name answer needs a look.
  An unplaced location is `lat IS NULL AND geocode_attempts >= 3`.
- **Reset, no backfill.**
  Nothing is live.
  The migration creates the tables empty, and normalize, geocode and `privacy-holds mark` run again.

## Admin API

The location list stays one row per spelling and shows its location.
An edit names a location: it moves the spelling to the location with that key, creating it if needed, and writes `names_person` and any typed pin to the location.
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

## Before the reset

The operator lists the names with two pins and the held and handled rows from the current dev table into `tmp/`, which is untracked.
The reset drops them, and the list is how they are checked afterwards.
No location text goes into the repo or a PR.

## Open questions

- A reset also drops the researched and hand-placed pins.
  Dev has no `human` rows, but should research pins be exported to a place sheet first and imported again?
- Is 3 geocode attempts still right when one location now collects the misses of all its spellings?
