'use client'
import { Button } from '@project/ui/components/ui/button'
import { Tabs } from '@project/ui/components/ui/tabs'
import { electionId, electionName, isCounted, pickerLabel, yearOf } from '@/lib/elections/turnout'
import type { Election, MissingElection } from '@/lib/elections/types'

interface Props {
  elections: Election[]
  selectedId: string
  onSelect: (id: string) => void
}

// A year first, then an election in it. An election with no turnout counts is listed, disabled,
// with the reason, so a reader sees it exists and why it has no shading.
export function ElectionPicker({ elections, selectedId, onSelect }: Props) {
  const selected = elections.find((e) => electionId(e) === selectedId)
  const year = selected ? yearOf(selected) : yearOf(elections.at(-1)!)
  const years = [...new Set(elections.map(yearOf))]
  const inYear = elections.filter((e) => yearOf(e) === year)
  const gaps = inYear.filter((e): e is MissingElection => !isCounted(e))

  // A year opens on its latest election that has turnout.
  const openYear = (next: string) => {
    const latest = elections.filter((e) => yearOf(e) === next && isCounted(e)).at(-1)
    if (latest) onSelect(electionId(latest))
  }

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4">
      <div className="flex flex-col gap-1.5 sm:flex-row sm:items-center sm:gap-4">
        <span className="w-16 shrink-0 text-sm text-muted-foreground">Year</span>
        <Tabs
          className="w-full overflow-x-auto"
          items={years.map((y) => ({ id: y, label: y }))}
          value={year}
          onChange={openYear}
        />
      </div>
      <div className="flex flex-col gap-1.5 sm:flex-row sm:items-center sm:gap-4">
        <span className="w-16 shrink-0 text-sm text-muted-foreground">Election</span>
        <div role="group" aria-label="Election in this year" className="flex flex-wrap gap-1.5">
          {inYear.map((election) => {
            const id = electionId(election)
            if (!isCounted(election)) {
              return (
                <Button
                  key={id}
                  variant="outline"
                  size="lg"
                  disabled
                  title={`No turnout figures. ${election.missing}`}
                  className="border-dashed"
                >
                  {pickerLabel(election)}
                  <span className="text-xs font-semibold opacity-80">no data</span>
                </Button>
              )
            }
            return (
              <Button
                key={id}
                variant={id === selectedId ? 'default' : 'outline'}
                size="lg"
                aria-pressed={id === selectedId}
                onClick={() => onSelect(id)}
              >
                {pickerLabel(election)}
                {election.preliminary && (
                  <span className="text-xs font-semibold opacity-80">prelim.</span>
                )}
              </Button>
            )
          })}
        </div>
      </div>
      {(selected?.note || gaps.length > 0) && (
        <p className="text-sm text-muted-foreground">
          {selected?.note ? `${selected.note}. ` : ''}
          {gaps.map((g) => `The ${electionName(g)} has no turnout figures. ${g.missing}`).join(' ')}
        </p>
      )}
    </div>
  )
}
