'use client'
import { useState } from 'react'
import { RegisteredVsResidents } from '@/components/elections/registered-vs-residents'
import { ElectionResults } from '@/components/elections/election-results'
import { RegisteredChart } from '@/components/elections/registered-chart'
import { TurnoutChart } from '@/components/elections/turnout-chart'
import { TurnoutSection } from '@/components/elections/turnout-section'
import { electionId, isCounted } from '@/lib/elections/turnout'
import type { ElectionsFile } from '@/lib/elections/types'

// One selected election drives the map, the table and, below them, the charts.
export function ElectionsView({ data }: { data: ElectionsFile }) {
  const [selectedId, setSelectedId] = useState(() =>
    electionId(data.elections.filter(isCounted).at(-1)!),
  )

  const counted = data.elections.filter(isCounted)
  const selected = data.elections.find((e) => electionId(e) === selectedId)!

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
      <div className="grid gap-4 lg:grid-cols-2">
        <TurnoutChart elections={counted} selectedId={selectedId} onSelect={setSelectedId} />
        <RegisteredChart elections={counted} selectedId={selectedId} onSelect={setSelectedId} />
      </div>
      <RegisteredVsResidents population={data.population} elections={counted} />
    </div>
  )
}
