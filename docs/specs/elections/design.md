# Elections: design

**Status:** In progress
**Created:** 2026-12-01
**Updated:** 2026-12-01

## What it is

`/elections` shows how Lebanon votes, in four parts.
A turnout map shades the three wards by the share of their checklist that voted, for any of the 24 elections since 2015.
Charts show turnout over the years, registered voters by ward, and registered voters beside residents.
How the population has grown is on its own page, `/population`, which reads the population series from the same file.
Race results and ballot questions show the winners and the yes and no counts for the picked city election.
The first prototypes are `tmp/elections-prototypes.html` and `tmp/elections-prototype.html`, which are untracked.

## Data flow

```
City Clerk results sheets ──▶ pipeline (later) ──▶ elections.json on R2 ──▶ page
Census population estimates ─┘
```

Today the page reads a typed module, `web/lib/elections/data.ts`, shaped like the file the pipeline will write.
The turnout counts, races, ballot questions, population series and ward outlines in it are real.
State and federal races are not exported, and no party is.
Swapping the module for a fetched file is one change in `web/lib/elections/index.ts`, which is the only place the page asks for data.

The file holds three things:

```ts
interface ElectionsFile {
  elections: Election[]        // by date; a ward count, or `missing` with the reason
  wards: Record<'1' | '2' | '3', [number, number][]>   // outline, [lng, lat]
  population: { years: number[]; places: { name: string; values: number[] }[] }
}
```

## Key decisions

- **Recharts, through `shared/components/ui/chart.tsx`.**
  Connor chose it for the real build, and the project already ships it.
  The prototypes' hand-built SVG charts are not carried over.
- **The map reuses the police map's MapLibre setup**: the worker URL, the style from `NEXT_PUBLIC_MAP_STYLE_URL`, and the same error state.
  The shading goes under the basemap's labels, so street names stay readable.
- **Turnout is ballots cast over names on the checklist, per ward.**
  March city sheets say "registered voters" and state sheets say "names on checklist".
  They are different counts, so the registered-voters-and-residents chart uses only the March city election, which is held every year.
- **One selection drives the map and the charts.**
  Picking an election in the picker or clicking a point or column on a chart moves all of them.
- **An election with no usable counts is listed but disabled, with the reason.**
  Three have none.
- **Preliminary results are marked**, as hollow points and a badge, until the clerk marks them final.
- **No slider component existed**, so the start-year slider is the shadcn Slider on Base UI.

## Officials and ballot questions

`/elections/officials` lists elected seats only: the City Council, School Board and Library Trustees, with ward officers in a fold-out.
State and federal representatives are a link to the city's page.
It is built from election winners only, so roles, appointments and resignations are not shown.
City council data is separate from elections and comes later.
The page is reachable by URL only until the export writes it.

`/elections/question` shows one ballot question: city, school district or state constitution.
The ballot's wording comes first.
An AI title and summary follow, labeled and marked unverified, and only where there is wording to check them against.
A state question shows Lebanon's vote and no passed or failed, since a statewide vote decides it.
A result shows only when the share needed to pass is on record.
A question with no wording on record, such as one from 2015 to 2019, says the clerk's results don't include it.

The shapes are `electionsFileSchema` in `shared/lib/schemas.ts`.

Vision lines served: "Elected officials are fair subjects for pages about their public record", "Report what the record says" and "the original wording comes first, and the summary is labeled as AI-written and unverified".

## Not in this version

State and federal races, a ward lookup, candidate history, party registration, and a CSV download per chart.
