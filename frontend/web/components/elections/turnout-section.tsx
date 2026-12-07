'use client'
import { useState } from 'react'
import { ElectionPicker } from '@/components/elections/election-picker'
import { WardMap } from '@/components/elections/ward-map'
import { WardTable } from '@/components/elections/ward-table'
import { electionId, isCounted } from '@/lib/elections/turnout'
import type { ElectionsFile } from '@/lib/elections/types'

interface Props {
  data: ElectionsFile
  selectedId: string
  onSelect: (id: string) => void
}

// The picker, the map and the ward table for the chosen election.
export function TurnoutSection({ data, selectedId, onSelect }: Props) {
  const [hovered, setHovered] = useState<number | null>(null)
  const election = data.elections.find((e) => electionId(e) === selectedId)

  return (
    <section aria-labelledby="turnout-heading" className="flex flex-col gap-4">
      <div>
        <h2 id="turnout-heading" className="text-display-3">
          Turnout by ward
        </h2>
        <p className="mt-1 max-w-prose text-sm text-muted-foreground">
          Ballots cast as a share of the voters on each ward&apos;s checklist, from the City
          Clerk&apos;s results since 2015.
        </p>
      </div>

      <ElectionPicker elections={data.elections} selectedId={selectedId} onSelect={onSelect} />

      {election && isCounted(election) && (
        <div className="grid overflow-hidden rounded-xl border border-border bg-card shadow-md md:grid-cols-3">
          <div className="h-130 md:col-span-2">
            <WardMap wards={data.wards} election={election} onHover={setHovered} />
          </div>
          <div className="border-t border-border md:border-t-0 md:border-l">
            <WardTable election={election} hovered={hovered} />
          </div>
        </div>
      )}

      <p className="max-w-prose border-l-3 border-chart-1 pl-3 text-sm text-muted-foreground">
        Each ward is shaded by its turnout, from the lowest to the highest ward in that election,
        and the percentage shown is the real figure. Ward outlines are the 2020 Census voting
        districts on an OpenFreeMap basemap.
      </p>
    </section>
  )
}
