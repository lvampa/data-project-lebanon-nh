'use client'
import { useState } from 'react'
import { Tabs } from '@project/ui/components/ui/tabs'
import { ElectionPicker } from '@/components/elections/election-picker'
import { WardMap } from '@/components/elections/ward-map'
import { WardTable } from '@/components/elections/ward-table'
import { electionId, isCounted, type Scale } from '@/lib/elections/turnout'
import type { ElectionsFile } from '@/lib/elections/types'

interface Props {
  data: ElectionsFile
  selectedId: string
  onSelect: (id: string) => void
}

// The picker, the map and the ward table for the chosen election.
export function TurnoutSection({ data, selectedId, onSelect }: Props) {
  const [scale, setScale] = useState<Scale>('fit')
  const [hovered, setHovered] = useState<number | null>(null)
  const election = data.elections.find((e) => electionId(e) === selectedId)

  return (
    <section aria-labelledby="turnout-heading" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="turnout-heading" className="text-display-3">
            Turnout by ward
          </h2>
          <p className="mt-1 max-w-prose text-sm text-muted-foreground">
            Ballots cast as a share of the voters on each ward&apos;s checklist, from the City
            Clerk&apos;s results since 2015.
          </p>
        </div>
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <span>Scale</span>
          <Tabs
            variant="pill"
            items={[
              { id: 'fit', label: 'Fit to this election' },
              { id: 'fixed', label: '0 to 100%' },
            ]}
            value={scale}
            onChange={(id) => setScale(id as Scale)}
          />
        </div>
      </div>

      <ElectionPicker elections={data.elections} selectedId={selectedId} onSelect={onSelect} />

      {election && isCounted(election) && (
        <div className="grid overflow-hidden rounded-xl border border-border bg-card shadow-md md:grid-cols-3">
          <div className="h-130 md:col-span-2">
            <WardMap wards={data.wards} election={election} scale={scale} onHover={setHovered} />
          </div>
          <div className="border-t border-border md:border-t-0 md:border-l">
            <WardTable election={election} scale={scale} hovered={hovered} />
          </div>
        </div>
      )}

      <p className="max-w-prose border-l-3 border-chart-1 pl-3 text-sm text-muted-foreground">
        <b>Shading.</b> Each ward&apos;s color and opacity follow its turnout. &ldquo;Fit to this
        election&rdquo; spans the lowest to highest ward, rounded out by a point, so a few points of
        difference show. &ldquo;0 to 100%&rdquo; keeps the colors comparable across elections. The
        percentage on each ward is the real figure either way. Basemap: OpenFreeMap Positron, the
        police map&apos;s style. Ward outlines: 2020 Census voting districts, to be checked against
        the city&apos;s current ward map.
      </p>
    </section>
  )
}
