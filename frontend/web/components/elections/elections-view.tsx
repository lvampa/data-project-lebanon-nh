'use client'
import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { flushSync } from 'react-dom'
import { AboutTheseNumbers } from '@project/ui/components/site/about-these-numbers'
import { CLERK_RESULTS } from '@/lib/elections/clerk'
import { FullResults } from '@/components/elections/full-results'
import { RegisteredVsResidents } from '@/components/elections/registered-vs-residents'
import { ElectionChoice } from '@/components/elections/election-choice'
import { ElectionResults, hasResults } from '@/components/elections/election-results'
import { RegisteredChart } from '@/components/elections/registered-chart'
import { TurnoutChart } from '@/components/elections/turnout-chart'
import { TurnoutSection } from '@/components/elections/turnout-section'
import { popFor } from '@/lib/population/population'
import { electionId, isCounted } from '@/lib/elections/turnout'
import type { CountedElection, Election, ElectionsFile } from '@/lib/elections/types'
import { Await } from '@/components/data-status'
import { SectionContents } from '@/components/elections/section-contents'
import { usePageSections, type Section } from '@/components/use-page-sections'
import { scrollToSection } from '@/lib/scroll-to-section'
import { mapData, type DataState } from '@/components/use-data-file'
import type { ElectionsExport } from '@/components/elections/use-elections'

function subscribeToHash(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

// The links under the title are the page's sections, read from its headings.
export function ElectionsHeader({ sections = [] }: { sections?: Section[] }) {
  return (
    <header>
      <p className="eyebrow">Elections</p>
      <h1 className="mt-1.5 text-display-2">Lebanon Election Data</h1>
      <p className="mt-2 max-w-prose text-muted-foreground">
        Lebanon election results from city sources, going back to 2015. These results are visualized
        to show each election in detail and trends over time.
      </p>
      {/* Below the widest screens the margin has no room for the column of sections, so the
          links sit under the title. */}
      <nav aria-label="On this page" className="mt-3 3xl:hidden">
        <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
          {sections.map((section) => (
            <li key={section.id}>
              <a
                href={`#${section.id}`}
                onClick={(event) => {
                  if (scrollToSection(section.id)) event.preventDefault()
                }}
                className="font-medium text-primary underline underline-offset-4 hover:no-underline"
              >
                {section.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  )
}

// How far below the top of the window a heading counts as the one being read.
const READING_LINE = 200

// One picked election drives the turnout map, the results and the winners; the charts show
// every election. A ready file has at least one counted election.
export function ElectionsView({ file }: { file: DataState<ElectionsExport> }) {
  const data = file.status === 'ready' ? file.data : null
  const counted = data?.elections.filter(isCounted) ?? []
  // Opens on the latest election with results, so no section starts out empty.
  const latest = counted.findLast(hasResults) ?? counted.at(-1)
  const [picked, setPicked] = useState<string | null>(null)
  const content = useRef<HTMLDivElement>(null)
  const sections = usePageSections(content)

  // A link into the page, such as /elections#decided-heading, scrolls to its target, and again
  // once the data has rendered what is above it. A race link also opens that race's election.
  // Both stop once the reader picks an election.
  const hash = useSyncExternalStore(
    subscribeToHash,
    () => window.location.hash,
    () => '',
  )
  const linkedDate = /^#race-(\d{4}-\d{2}-\d{2})-/.exec(hash)?.[1]
  const linked = counted.find((e) => e.date === linkedDate)
  const selectedId = picked ?? (linked ? electionId(linked) : latest ? electionId(latest) : null)
  // The caller renders this only for a ready file with a counted election, so both exist.
  const view = mapData(file, (ready): Shown => ({
    data: ready,
    counted,
    selected: ready.elections.find((e) => electionId(e) === selectedId)!,
    selectedId: selectedId!,
  }))
  const loaded = data !== null

  useEffect(() => {
    if (picked === null && hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash, picked, loaded])

  // Sections change height with the election, so the heading being read stays where it was.
  function pick(id: string) {
    const heading = [...content.current!.querySelectorAll('h2[id]')]
      .filter((h) => h.getBoundingClientRect().top < READING_LINE)
      .at(-1)
    const before = heading?.getBoundingClientRect().top ?? 0
    flushSync(() => setPicked(id))
    const shift = heading?.isConnected ? heading.getBoundingClientRect().top - before : 0
    if (shift) window.scrollBy({ top: shift, behavior: 'instant' })
  }

  const page = (
    <div className="flex min-w-0 flex-1 flex-col gap-12">
      <ElectionsHeader sections={sections} />
      <div ref={content} className="relative flex flex-col gap-12">
        <TurnoutSection view={view} />
        <section aria-labelledby="voters-heading" className="flex flex-col gap-4">
          <h2 id="voters-heading" className="scroll-mt-24 text-display-3">
            Voter Turnout Over Time
          </h2>
          <Await states={[view]} reserve="min-h-96">
            {([shown]) => <Charts shown={shown} />}
          </Await>
        </section>
        <ElectionResults
          election={mapData(view, (shown) => shown.selected)}
          population={data?.population}
        />
        <FullResults file={file} />
        {/* In the margin beside the page, so the sections keep the page's full width. */}
        <aside className="absolute inset-y-0 left-full ml-12 hidden w-52 3xl:block">
          <SectionContents sections={sections} />
        </aside>
      </div>
    </div>
  )

  return (
    <div className="flex flex-col gap-6 lg:flex-row lg:gap-8">
      <ElectionChoice view={view} onSelect={pick} />
      {page}
    </div>
  )
}

interface Shown {
  data: ElectionsFile
  counted: CountedElection[]
  selected: Election
  selectedId: string
}

function Charts({ shown: { data, counted } }: { shown: Shown }) {
  return (
    <div className="flex flex-col gap-12">
      <div className="grid gap-4 lg:grid-cols-2">
        <TurnoutChart elections={counted} />
        <RegisteredChart elections={counted} />
      </div>
      {popFor(data.population, 'Lebanon').length > 0 && counted.some((e) => e.kind === 'city') && (
        <RegisteredVsResidents population={data.population} elections={counted} />
      )}
      <AboutTheseNumbers source={CLERK_RESULTS} aboutHref="/about#elections">
        <p className="mt-2">
          Turnout is ballots cast over the names on the checklist. March sheets call that count
          registered voters and state sheets call it names on checklist, which are not quite the
          same.
        </p>
      </AboutTheseNumbers>
    </div>
  )
}
