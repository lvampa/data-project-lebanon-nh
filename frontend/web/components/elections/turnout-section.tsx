'use client'
import { useState } from 'react'
import { WardMap } from '@/components/elections/ward-map'
import { WardTable } from '@/components/elections/ward-table'
import { electionId, isCounted } from '@/lib/elections/turnout'
import type { ElectionsFile } from '@/lib/elections/types'
import { Await } from '@/components/data-status'
import type { DataState } from '@/components/use-data-file'

function TurnoutHeading() {
  return (
    <h2 id="turnout-heading" className="scroll-mt-24 text-display-3">
      Voter Turnout by Ward
    </h2>
  )
}

interface Props {
  data: ElectionsFile
  selectedId: string
}

export function TurnoutSection({ view }: { view: DataState<Props> }) {
  return (
    <section aria-labelledby="turnout-heading" className="flex flex-col gap-4">
      <TurnoutHeading />
      <Await states={[view]} reserve="min-h-160 sm:min-h-145">
        {([shown]) => <Turnout data={shown.data} selectedId={shown.selectedId} />}
      </Await>
    </section>
  )
}

// The map and the ward table for the chosen election.
function Turnout({ data, selectedId }: Props) {
  const [hovered, setHovered] = useState<number | null>(null)
  const election = data.elections.find((e) => electionId(e) === selectedId)

  return (
    <>
      {election && isCounted(election) && (
        <div className="grid overflow-hidden rounded-xl border border-border bg-card shadow-md md:grid-cols-3">
          <div className="h-80 sm:h-130 md:col-span-2">
            <WardMap wards={data.wards} election={election} onHover={setHovered} />
          </div>
          <div className="border-t border-border md:border-t-0 md:border-l">
            <WardTable election={election} hovered={hovered} />
          </div>
        </div>
      )}

      <p className="border-l-3 border-chart-1 pl-3 text-sm text-muted-foreground">
        Shading runs from the lowest-turnout ward to the highest in that election. The labels show
        actual turnout. Ward outlines are 2020 Census voting districts, on an OpenFreeMap basemap.
      </p>
    </>
  )
}
