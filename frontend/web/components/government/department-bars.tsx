import { ChartCard } from '@/components/charts/chart-parts'
import { type BarRow } from '@/lib/government/budget'
import { dollars } from '@/lib/format'

// Horizontal bars, biggest first. The name sits above its bar so it reads the same on a phone.
export function DepartmentBars({ rows, title }: { rows: BarRow[]; title: string }) {
  const largest = Math.max(...rows.map((row) => row.amount), 1)
  return (
    <ChartCard title={title}>
      <ul aria-label={title} className="m-0 mt-3 flex list-none flex-col gap-3 p-0">
        {rows.map((row) => (
          <li key={row.name}>
            <div className="flex justify-between gap-3 text-sm">
              <span>{row.name}</span>
              <span className="tabular-nums">{dollars(row.amount)}</span>
            </div>
            <div className="mt-1 h-3 rounded-sm bg-muted" aria-hidden>
              <div
                className="h-full rounded-sm bg-chart-1"
                style={{ width: `${Math.max((row.amount / largest) * 100, 0.5)}%` }}
              />
            </div>
          </li>
        ))}
      </ul>
    </ChartCard>
  )
}
