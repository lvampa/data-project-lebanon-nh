'use client'
import { useEffect, useRef } from 'react'
import { Button } from '@project/ui/components/ui/button'
import { Tabs } from '@project/ui/components/ui/tabs'
import { cn } from '@project/ui/lib/utils'
import { electionId, electionName, isCounted, pickerLabel, yearOf } from '@/lib/elections/turnout'
import type { Election, MissingElection } from '@/lib/elections/types'

interface Props {
  elections: Election[]
  selectedId: string
  onSelect: (id: string) => void
  // Called when an election is chosen, but not when only the year changes.
  onElectionClick?: () => void
  // One thing under another, for a narrow column.
  stacked?: boolean
}

// A year first, then an election in it. An election with no turnout counts is listed, disabled,
// with the reason, so a reader sees it exists and why it has no shading.
export function ElectionPicker({
  elections,
  selectedId,
  onSelect,
  onElectionClick,
  stacked,
}: Props) {
  const selected = elections.find((e) => electionId(e) === selectedId)
  const year = selected ? yearOf(selected) : yearOf(elections.at(-1)!)
  const years = [...new Set(elections.map(yearOf))]
  const inYear = elections.filter((e) => yearOf(e) === year)
  const gaps = inYear.filter((e): e is MissingElection => !isCounted(e))

  const card = useRef<HTMLDivElement>(null)
  // A narrow row of years scrolls, so bring the picked one into it.
  useEffect(() => {
    const list = card.current?.querySelector<HTMLElement>('[role="tablist"]')
    const tab = list?.querySelector<HTMLElement>('[aria-selected="true"]')
    if (list && tab) {
      list.scrollLeft = tab.offsetLeft - list.offsetLeft - (list.clientWidth - tab.offsetWidth) / 2
    }
  }, [year])

  const row = cn('flex flex-col gap-1.5', !stacked && 'sm:flex-row sm:items-center sm:gap-4')
  const buttonLayout =
    stacked && 'h-auto min-h-9 justify-between py-1.5 text-left whitespace-normal'
  const label = 'w-16 shrink-0 text-sm text-muted-foreground'

  // A year opens on its latest election that has turnout.
  const openYear = (next: string) => {
    const latest = elections.filter((e) => yearOf(e) === next && isCounted(e)).at(-1)
    if (latest) onSelect(electionId(latest))
  }

  return (
    <div ref={card} className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4">
      <div className={row}>
        <span className={label}>Year</span>
        {/* Sideways only. Each tab sits 1px over the row's border, which would otherwise count
            as a vertical overflow and draw a scroll bar. */}
        <Tabs
          // In the column the years are a grid of even cells, edge to edge with the buttons below.
          variant={stacked ? 'pill' : undefined}
          className={
            stacked
              ? 'grid grid-cols-4 [&>button]:justify-center [&>button]:px-0'
              : 'w-full overflow-x-auto overflow-y-hidden'
          }
          items={years.map((y) => ({ id: y, label: y }))}
          value={year}
          onChange={openYear}
        />
      </div>
      <div className={row}>
        <span className={label}>Election</span>
        <div
          role="group"
          aria-label="Election in this year"
          className={cn('flex gap-1.5', stacked ? 'flex-col' : 'flex-wrap')}
        >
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
                  className={cn('border-dashed', buttonLayout)}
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
                className={cn(buttonLayout)}
                onClick={() => {
                  onSelect(id)
                  onElectionClick?.()
                }}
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
