import { Section } from '@/components/properties/section'
import { ASSESSOR } from '@/components/properties/sources'
import { percent } from '@/lib/elections/turnout'
import type { PropertiesSummary } from '@/lib/properties/types'
import { Await } from '@/components/data-status'
import type { DataState } from '@/components/use-data-file'

const SERIES = ['bg-chart-1', 'bg-chart-2', 'bg-chart-3', 'bg-chart-4', 'bg-chart-5']

// Bars by share, with each group's own color in both lists. "Other" is neutral.
function Bars({ title, rows }: { title: string; rows: { group: string; amount: number }[] }) {
  const total = rows.reduce((sum, row) => sum + row.amount, 0)
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-base font-semibold">{title}</h3>
      {rows.map((row, i) => {
        const share = total > 0 ? row.amount / total : 0
        return (
          <div key={row.group}>
            <div className="flex justify-between text-sm">
              <span>{row.group}</span>
              <span className="tabular-nums text-muted-foreground">{percent(share)}</span>
            </div>
            <div className="h-2.5 overflow-hidden rounded-sm bg-muted">
              <div
                className={`h-full rounded-sm ${row.group === 'Other' ? 'bg-muted-foreground' : SERIES[i % SERIES.length]}`}
                style={{ width: `${share * 100}%` }}
              />
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function LandUseSection({ summary }: { summary: DataState<PropertiesSummary> }) {
  return (
    <Section
      id="land-use"
      title="Land Use"
      source={ASSESSOR}
      aboutNote="Each parcel's land-use code is folded into five groups, and the rest are Other."
    >
      <Await states={[summary]} reserve="min-h-130 md:min-h-64">
        {([figures]) => <Figures summary={figures} />}
      </Await>
    </Section>
  )
}

function Figures({ summary }: { summary: PropertiesSummary }) {
  const groups = summary.land_use
  return (
    <>
      <div className="grid gap-6 md:grid-cols-2">
        <Bars
          title="By Parcels"
          rows={groups.map((g) => ({ group: g.group, amount: g.parcels }))}
        />
        <Bars
          title="By Assessed Value"
          rows={groups.map((g) => ({ group: g.group, amount: g.value }))}
        />
      </div>
    </>
  )
}
