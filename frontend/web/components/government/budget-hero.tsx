import type { ReactNode } from 'react'
import { describeChange, dollars, type Change } from '@/lib/government/budget'

// The headline: one fund's total for one kind, how it moved from the year before, and where it
// comes from.
export function BudgetHero({
  label,
  total,
  change,
  previousLabel,
  source,
}: {
  label: string
  total: number | null
  change: Change | null
  previousLabel: string
  source: ReactNode
}) {
  return (
    <div role="group" aria-label={label} className="rounded-2xl bg-accent p-6">
      <p className="eyebrow">{label}</p>
      <p className="mt-1 text-display-1 tabular-nums">
        {total === null ? 'Not added yet' : dollars(total)}
      </p>
      {change && (
        <p className="mt-1.5 text-base font-medium tabular-nums">
          {describeChange(change)} from {previousLabel}
        </p>
      )}
      <div className="mt-3">{source}</div>
    </div>
  )
}
