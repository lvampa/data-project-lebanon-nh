'use client'
import { useEffect, useState, useSyncExternalStore } from 'react'
import { QuestionsList } from '@/components/elections/questions-list'
import { RegisteredVsResidents } from '@/components/elections/registered-vs-residents'
import { ElectionResults } from '@/components/elections/election-results'
import { RegisteredChart } from '@/components/elections/registered-chart'
import { TurnoutChart } from '@/components/elections/turnout-chart'
import { TurnoutSection } from '@/components/elections/turnout-section'
import { electionId, isCounted } from '@/lib/elections/turnout'
import type { ElectionsFile } from '@/lib/elections/types'

function subscribeToHash(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

// One selected election drives the map, the table and, below them, the charts.
export function ElectionsView({ data }: { data: ElectionsFile }) {
  const counted = data.elections.filter(isCounted)
  const latestId = electionId(counted.at(-1)!)
  const [picked, setPicked] = useState<string | null>(null)

  // A link such as /elections#race-2025-03-11-ward-1-councilor opens that election and scrolls to
  // the race, until the reader picks another election.
  const hash = useSyncExternalStore(
    subscribeToHash,
    () => window.location.hash,
    () => '',
  )
  const linkedDate = /^#race-(\d{4}-\d{2}-\d{2})-/.exec(hash)?.[1]
  const linked = counted.find((e) => e.date === linkedDate && e.kind === 'city')
  const selectedId = picked ?? (linked ? electionId(linked) : latestId)
  const selected = data.elections.find((e) => electionId(e) === selectedId)!
  const setSelectedId = setPicked

  useEffect(() => {
    if (picked === null && linked) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash, linked, picked])

  return (
    <div className="flex flex-col gap-12">
      <header>
        <p className="eyebrow">Elections</p>
        <h1 className="mt-1.5 text-display-2">How Lebanon votes</h1>
        <p className="mt-2 max-w-prose text-muted-foreground">
          Turnout by ward for every election since 2015.
        </p>
      </header>
      <TurnoutSection data={data} selectedId={selectedId} onSelect={setSelectedId} />
      <ElectionResults election={selected} />
      <QuestionsList data={data} />
      <div className="grid gap-4 lg:grid-cols-2">
        <TurnoutChart elections={counted} selectedId={selectedId} onSelect={setSelectedId} />
        <RegisteredChart elections={counted} selectedId={selectedId} onSelect={setSelectedId} />
      </div>
      <RegisteredVsResidents population={data.population} elections={counted} />
    </div>
  )
}
