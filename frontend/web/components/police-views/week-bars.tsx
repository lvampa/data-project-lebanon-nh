import type { WeekFlag } from '@/lib/police-views/findings'
import { weekNote, weekRangeLabel, weekStart } from './weeks'

// A small bar per week, on a scale the caller shares across cards, and a line under it saying
// which weeks they are. `weeks` starts at week `first` of the year. A week missing logs, or
// still filling in, is striped instead of solid.
export function WeekBars({
  weeks,
  first,
  max,
  flags,
  since,
  noun,
}: {
  weeks: number[]
  first: number
  max: number
  flags: WeekFlag[]
  since: string
  noun: string
}) {
  const caption =
    weeks.length > 0
      ? `${noun.charAt(0).toUpperCase()}${noun.slice(1)} per week, ${weekRangeLabel(since, first, first + weeks.length - 1)}`
      : null
  return (
    <>
      <div
        className="mt-2.5 mb-1 flex h-10 items-end gap-px"
        role="img"
        aria-label={caption ?? `${noun} by week`}
      >
        {weeks.map((value, week) => (
          <div
            key={week}
            className={`min-w-0 flex-1 rounded-t-xs ${flags[week] ? 'week-incomplete' : ''}`}
            style={{
              height: `${(value / max) * 100}%`,
              backgroundColor: 'var(--chart-ink)',
            }}
            data-tip-title={`Week of ${weekStart(since, first + week)}`}
            data-tip={[`${value.toLocaleString('en-US')} ${noun}`, weekNote(flags[week])]
              .filter(Boolean)
              .join('\n')}
          />
        ))}
      </div>
      {caption && <p className="text-xs text-muted-foreground">{caption}</p>}
    </>
  )
}
