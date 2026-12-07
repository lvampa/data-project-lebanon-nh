import { count } from '@/lib/elections/turnout'

// The latest count, whatever year the slider is on.
export function PopulationTile({ total, year }: { total: number; year: number }) {
  return (
    <div role="group" aria-label="Total population" className="rounded-2xl bg-accent p-6">
      <span className="text-display-1 tabular-nums">{count(total)}</span>
      <p className="mt-1.5 text-sm text-muted-foreground">U.S. Census Bureau estimate, {year}</p>
    </div>
  )
}
