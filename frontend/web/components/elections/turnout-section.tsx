'use client'
import { useState } from 'react'
import { WardMap } from '@/components/elections/ward-map'
import { WardTable } from '@/components/elections/ward-table'
import { electionId, isCounted } from '@/lib/elections/turnout'
import type { ElectionsFile } from '@/lib/elections/types'
import { Await } from '@/components/data-status'
import type { DataState } from '@/components/use-data-file'
import { PageSection } from '@/components/page-section'
import { Panel } from '@/components/panel'

interface Props {
  data: ElectionsFile
  selectedId: string
}

export function TurnoutSection({ view }: { view: DataState<Props> }) {
  return (
    <PageSection id="turnout-heading" title="Voter Turnout by Ward" anchored>
      <Await states={[view]} reserve="min-h-160 sm:min-h-145">
        {([shown]) => <Turnout data={shown.data} selectedId={shown.selectedId} />}
      </Await>
    </PageSection>
  )
}

// The map and the ward table for the chosen election.
function Turnout({ data, selectedId }: Props) {
  const [hovered, setHovered] = useState<number | null>(null)
  const election = data.elections.find((e) => electionId(e) === selectedId)

  return (
    <>
      {election && isCounted(election) && (
        <Panel className="grid overflow-hidden md:grid-cols-3">
          <div className="h-80 sm:h-130 md:col-span-2">
            <WardMap wards={data.wards} election={election} onHover={setHovered} />
          </div>
          <div className="border-t border-border md:border-t-0 md:border-l">
            <WardTable election={election} hovered={hovered} />
          </div>
        </Panel>
      )}

      <p className="border-l-3 border-chart-1 pl-3 text-sm text-muted-foreground">
        Shading runs from the lowest-turnout ward to the highest in that election. The labels show
        actual turnout. Ward outlines are 2020 Census voting districts, on an OpenFreeMap basemap.
      </p>
    </>
  )
}
