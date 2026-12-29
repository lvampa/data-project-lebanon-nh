# Page shell: design

**Status:** Approved
**Created:** 2026-12-27
**Updated:** 2026-12-27

## What it is

Every data page draws its own frame first and fills in the data after.
Today a data page renders only the loader until all of its files arrive, then swaps in the whole page.
The title, intro and sections appear late, and the page jumps when they do.
After this change the title never moves: what the page knows without data is there on first paint, and each section waits for its own data in place.

It serves the reader, not a vision line: a page that jumps reads as broken, and the title is the one thing a visitor needs to know they are in the right place.

## The pattern

- **Header is static.**
  The eyebrow, `h1` and intro of every page render outside any data gate.
- **Sections are static, their bodies wait.**
  A section's heading, source line and about note render at once.
  Only the body waits on the files that body needs.
- **A waiting body holds its space.**
  It reserves about the height its content will take, and shows the 56px loader centered in that space.
  A space the height of one control, such as the property search, takes the 28px button loader, so nothing shrinks.
  The box is marked busy and the loader is hidden from screen readers.
  Heights come from the section's own layout (a chart's height, the map's full height), so the swap moves nothing below it.
- **A failed file fails only the bodies that read it.**
  Each such body shows a compact error with its own Try again, with no heading and no alert.
  The retry is shared because each page holds one `useDataFile` per file and passes its state down.
  A section must never add a second `useDataFile` for a file the page already reads.
- **A page speaks once.**
  `PageStatus`, rendered once by each page, holds the one loading status and the one error alert for screen readers.
- **Small numbers in a header wait in place.**
  A figure inside a sentence or a tile (a total, a date) holds a fixed width until it arrives, so the line does not reflow.
  No skeleton bars for now; the loader stays the one waiting sign.
  While it waits, screen readers hear "loading" there.
  If the file fails or has no figure to give, the sentence or line that holds it is left out.

## Building it

Extend `DataStatus` (`frontend/web/components/data-status.tsx`) rather than add a second status component:
it takes a class for the reserved height, and a size for the loader.

Add one small wrapper that gates a body on its states and renders it when they are ready:

```tsx
<Await states={[summary]} reserve="h-80">
  {([figures]) => <TaxChart summary={figures} />}
</Await>
```

It is `Await` in `data-status.tsx`, and it takes a render function.
`mapData`, beside `useDataFile`, turns a file's state into the state of what a body needs from it.
`Figure`, beside it, holds the width of a number in a line of text.
It must keep the data's types, so a body never sees a file that is not ready.

The loaded and the waiting page share their layout, so they cannot drift.
The elections view takes the file's state and gates each body itself.
The officials, population, question and parcel pages share a frame or a top with their loaded views.

Pages in scope, each moved to the pattern:

- Public Safety (`app/public-safety/page.tsx`) and Incidents (`app/incidents/page.tsx`).
- Properties (`components/properties/properties-view.tsx`) and the parcel page (`parcel-view.tsx`).
  The parcel page's title is its address, which is data, so only its link back and parcel ID show while it waits.
  The question page's title is the question, so only its link back and eyebrow show.
- Government: budget, staff and meetings views.
- Population and the three elections screens (results, officials, question page).

Where a page's header holds data (a count in the intro), that figure follows the small-numbers rule.

## Limits

- Population has no section headings outside its chart cards, so everything under its header waits.
- On Elections the chart cards below the three sections wait as one block, since their titles live inside the charts.
- A body whose length depends on the data, such as the staff directory or the meeting list, can still move what follows it.
- The views on Public Safety other than the map keep their "Loading the activity" line while `activity.json` arrives.

## Testing

For each page in scope, a test renders the page with every file still loading and finds its `h1` and section headings.
A second test makes one file fail and checks that only the sections reading it show the error, with one alert.
The sample data server's `loading` and `error` modes (`/__sample/<file>/<mode>`) are the manual check.
With an export folder those URLs take a POST.

## Rejected

- **Skeleton screens.**
  The operator prefers the existing loader for now, and skeletons would need a design for every section.
- **Server-rendering the data.**
  The site is a static export that fetches its data in the browser, by design, so a rebuild is not needed for new data.
- **One page-level loader below a static header.**
  Simpler, but the sections still appear all at once and push the footer, and one failed file blanks the whole page.
