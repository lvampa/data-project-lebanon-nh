import { AboutTheseNumbers } from '@project/ui/components/site/about-these-numbers'
import { ABOUT_PROPERTIES, ASSESSOR } from '@/components/properties/sources'
import { money } from '@/lib/properties/format'
import type { PropertiesSummary } from '@/lib/properties/types'

// The headline: the median assessed single-family home, and how it moved.
export function MedianTile({ summary }: { summary: PropertiesSummary }) {
  const { value, previous_value } = summary.median_home
  const year = summary.assessment_year
  const change = previous_value ? Math.round((value / previous_value - 1) * 100) : null
  const revalued = year === summary.revaluation_year
  return (
    <div>
      <div
        role="group"
        aria-label="Median single-family home"
        className="rounded-2xl bg-accent p-6"
      >
        <span className="text-display-1 tabular-nums">{money(value)}</span>
        <p className="mt-1.5 text-sm text-muted-foreground">
          Median assessed value of a single-family home, {year}.
          {change !== null &&
            ` ${change >= 0 ? 'Up' : 'Down'} ${Math.abs(change)}% from ${year - 1}${revalued ? ', after the city revalued every property' : ''}.`}
        </p>
      </div>
      <AboutTheseNumbers source={ASSESSOR} aboutHref={ABOUT_PROPERTIES}>
        <p className="mt-2">
          The median of the assessed values the assessor lists for single-family homes in {year}.
        </p>
      </AboutTheseNumbers>
    </div>
  )
}
