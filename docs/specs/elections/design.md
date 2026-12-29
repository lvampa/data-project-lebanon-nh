# Elections: design

**Status:** In progress
**Created:** 2026-12-01
**Updated:** 2026-12-22

## What it is

`/elections` shows how Lebanon votes, in four parts.
A turnout map shades the three wards by the share of their checklist that voted, for any of the 24 elections since 2015.
Charts show turnout over the years, registered voters by ward, and registered voters beside residents.
How the population has grown is on its own page, `/population`, which reads the population series from the same file.
Race results and ballot questions show the winners and the yes and no counts for the picked election.
The first prototypes are `tmp/elections-prototypes.html` and `tmp/elections-prototype.html`, which are untracked.

## Data flow

```
City Clerk results sheets ──▶ Postgres ──▶ report-gen ──▶ elections.json on R2 ──▶ page
Census population estimates ─┘
```

The pages fetch `elections.json` and check it against `electionsFileSchema`.
Sample mode and tests build the same file from `web/scripts/sample/`.
Every race is exported, state, county and federal ones too, and no candidate's party is.
A primary race carries its party ballot, since a primary has one race per party for each office.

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
- **One picker, always in reach, drives the sections about a single election.**
  It drives the ward map and table, the race results and who was elected.
  The turnout charts and the Full Election Data table show every election, so the picker leaves them alone.
  On wide screens the picker is a sticky column on the left.
  On narrower ones it is a strip under the header that opens a sheet from the top.
  Nothing is fixed to the bottom of a phone screen, where it would get in the way of scrolling.
  Two pickers, one per section, were rejected because a reader had to scroll to find the right one.
- **The section links are read from the page's headings**, so a section that shows only for some elections never leaves a dead link.
- **An election with no usable counts is listed but disabled, with the reason.**
  Three have none.
- **Preliminary results are marked**, as hollow points and a badge, until the clerk marks them final.
- **No slider component existed**, so the start-year slider is the shadcn Slider on Base UI.

## Officials and ballot questions

`/government/officials` lists elected seats only, grouped City (the City Council and Library Trustees) and School District (the School Board), with ward officers in a fold-out.
It moved from `/elections/officials`, and `public/_redirects` sends the old path there.
State and federal representatives are a link to the city's page.
It is built from election winners only, so roles, appointments and resignations are not shown.
City council data is separate from elections and comes later.
The Elections page shows the picked election's results in three sections: Elected Official Race Results (the city's offices), School Board Results and Ballot Question Results.
Each section stays on the page and says so when the election has nothing for it, so the section links do not change with the pick.
Each race card gives the winners' share of ballots and registered voters, and of residents for a citywide seat.
A state election's races sit in Elected Official Race Results too, with a Lebanon only chip and no winner, since the seat is decided by the whole state, county or district.
Full Election Data is one table of every race and ballot question, newest first, with its filters (year, type, level and result) in the column headers.
A race row gives the first winner, or for a state election the leader in Lebanon, with that candidate's votes and shares.
A primary's party shows as a chip, blue for Democrat and raspberry for Republican, the first two chart colors.
The page is reachable by URL only until the export writes it.

`/elections/question` shows one ballot question: city, school district or state constitution.
The ballot's wording comes first.
An AI summary follows, labeled and marked unverified, and only where there is wording to check it against.
There is no AI title.
A state question shows Lebanon's vote and no passed or failed, since a statewide vote decides it.
A result shows only when the share needed to pass is on record.
A question with no wording on record, such as one from 2015 to 2019, says the clerk's results don't include it.

The shapes are `electionsFileSchema` in `shared/lib/schemas.ts`.

Vision lines served: "Elected officials are fair subjects for pages about their public record", "Report what the record says" and "the original wording comes first, and the summary is labeled as AI-written and unverified".

## Not in this version

A ward lookup, candidate history, party registration, and a CSV download per chart.
