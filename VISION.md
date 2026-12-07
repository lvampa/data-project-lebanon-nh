# Vision

<!-- vision: author-approved 2026-12-07 -->

`Lebanon Data Project` exists so that people in Lebanon, NH can see how their town runs, from the town's own public records.
It serves residents who will never read a police log, an assessor card, a sample ballot or a results sheet, and it turns those scattered records into plain pages, counts and maps.
It owns exactly one thing: a faithful, readable account of how Lebanon runs, translated from its public records just enough to be read.

## Keep everything, publish a careful view

Every page the project downloads is archived as it arrived, and nothing scraped is thrown away.
Scrapers collect every field a source offers, and what to publish is decided at the export, not at the scrape.
The public site reads database views built for it, never the tables, so a rule lives in one place and fails closed.
The public site shows a recent window, such as the last year of police calls, while the archive and the admin keep the full history.
A change that publishes a new field says who it could hurt and how the export holds it back.

## Public roles, never private people

Elected officials are fair subjects for pages about their public record, because the records are about their public work.
Police officers appear by name on the calls they handled, with the counts the log supports, and city staff appear in the staff directory; neither gets a bio or a profile page.
Whether appointed officials, such as board members, get pages like elected officials is not decided yet; until it is, they don't.
Private people are not fair subjects: callers, people named in the police log, and members of the public at meetings.
The free site has two maps that never link to each other.
The places map shows what is on each parcel: owner, value, tax, sales, zoning and permits.
The activity map shows what happens: police calls and issue reports.
No page puts a parcel's owner beside the police calls or complaints at that address.
The project does not help anyone find a person or their home by name, so properties are found by address, not by owner.
The one exception is ownership hidden behind a company: the project does show who stands behind an LLC that owns property in Lebanon.
The project shows who owns Lebanon: owners of many parcels, and the most valuable properties.
Companies, institutions and governments are named there; a private individual is not, and the reader can look them up on the city's own records.
A location that names or describes a private person publishes only its street, and a place named after a person is still a place.
The privacy rules for police data apply to everyone, on the free site and in every paid tool.
Public issue reports to the city, noise complaints included, publish with their location and description, and never with the reporter's name.
Real resident strings never go into the repo, a PR or a spec; examples use placeholders.
Anyone can ask to have a record about them reviewed, and the site says how.

## Report what the record says

A page says what happened, where, who called and how it ended, and never who did it or why.
Counts follow a written rule, like a place's total, and the site never ranks by raw mentions of a name.
The project shows where police direct their time and which places draw the most public resources, keeping what happened at a place apart from what only happened near it.
Every figure names its source, links to it and says how it was counted.
A chart or figure should explain itself through its design, and where it cannot, it gets a short plain explanation of how to read it.
The project is independent and nonpartisan, and it tells no one how to vote.

## Rules first, AI where they run out

Fixed rules go first, and AI sees only what the rules cannot settle.
Each AI answer is stored with where it came from, reused, and outranked by a person's decision, which survives a reset.
AI does two jobs, held to different rules.
Normalizing turns messy record text into clean values: a call type's plain name, a standard address, a kind of place, whether text names a person, or the right map feature from a list of real ones.
Those values publish as the site's own, measured by evals and corrected by a person's decision, and the AI policy page says how they are made.
AI never invents a fact, a name or a coordinate; when it places something, it picks among real map features or none.
Summarizing writes plain prose about a record, such as a ballot question; the original wording comes first, and the summary is labeled as AI-written and unverified.
The AI work is built as a proper AI project: versioned prompts, evals against a labeled set that every prompt or model change must pass, and calls through the API.
The labeled set is made from real examples with names and identifying details changed.
Until the project can pay for API calls, AI runs on the maintainer's own plan.

## Pays its own way

The project pays for its own hosting, compute and AI, and can pay its maintainer a modest sum; it does not aim for profit.
The money comes from donations and from paid users.
Paid users pay for tools, not for records: generated reports, alerts, direct access, and search that answers more complex questions.
Paid users can see the full data, each record with its source, except where the privacy rules for police data or the law hold something back.
The free site is a static export of recent records, such as the last year of dense data like police calls; that window is a limit of static hosting, not a way of holding records back.
The maintainer does not pay out of pocket for running costs, AI included, beyond what the project can carry.

## Small enough for one person

Running costs stay small: a static site, data files on object storage, and pipelines run by hand or by Airflow on the maintainer's machine.
Operations start as the smallest thing that works, like a hand-run, dated backup.
Tools are chosen for what the project needs, not for practice, and no new tool, service or dependency comes in without the maintainer's direct approval.
Every write is idempotent, every job holds its own lock, and a failed run leaves the data as it was.

## Scope

It is not a news site, a people search, a watchdog that accuses, or a real estate listing service.
Its subject is the City of Lebanon, NH, including West Lebanon.
Data from surrounding towns, New Hampshire, New England and the US comes in, when it can, for perspective: lighter than Lebanon's, and there to show how Lebanon compares.
It gets data within each source's terms of use, and never logs in to get a record.
Working around a block, such as with a stealth browser, is a gray area: the source's terms are read first, and the maintainer decides before it is built.

A change aligns when it makes a Lebanon public record easier to read, keeps the source one click away, and keeps private people out of what is published.
A change should be resisted when it names or locates a private person, adds judgment the record does not support, adds cost or upkeep one person cannot carry, or gets data outside a source's terms of use.
