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
The turnout counts, the population series and the ward outlines in it are real.
City races and ballot questions are not in the module yet, so the page says an election's results are not published.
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

## Not in this version

State and federal races, a ward lookup, candidate history, party registration, and a CSV download per chart.
