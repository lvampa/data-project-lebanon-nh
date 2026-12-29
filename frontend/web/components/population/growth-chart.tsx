'use client'
import { CartesianGrid, Line, LineChart, ReferenceLine, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import { TipBox } from '@/components/charts/chart-parts'
import {
  growthSince,
  niceStep,
  sharpChanges,
  yearTicks,
  type Jump,
  type Population,
} from '@/lib/population/population'
import { signed } from '@/lib/format'

export const COLORS: Record<string, string> = {
  Lebanon: 'var(--chart-1)',
  'Grafton County': 'var(--chart-3)',
  'New Hampshire': 'var(--chart-2)',
  Hanover: 'var(--chart-4)',
  Claremont: 'var(--chart-5)',
}

const config: ChartConfig = Object.fromEntries(
  Object.entries(COLORS).map(([name, color]) => [name, { label: name, color }]),
)

// Names each sharp one-year change. The cause is not known, so none is given.
function describeJumps(jumps: Jump[]): string {
  const changes = jumps.map(
    ({ place, year, percent }) =>
      `${place} ${percent < 0 ? 'falls' : 'rises'} ${Math.round(Math.abs(percent))}% in ${year}`,
  )
  return `Sharp one-year changes in the Census Bureau's estimates: ${changes.join(', ')}. The cause is not confirmed.`
}

// Percent change from the chosen year for Lebanon and four places to compare it with. Every line
// starts at 0, so the lines compare growth, not size.
// It sits beside the count chart in one card with one legend, so it has no labels of its own.
export function GrowthChart({ population, since }: { population: Population; since: number }) {
  const allJumps = sharpChanges(population)
  const jumps = allJumps.filter((jump) => jump.year > since)
  const first = population.years.indexOf(since)
  const years = population.years.slice(first)
  const series = population.places
    .map((place) => ({ name: place.name, pct: growthSince(place.values, first) }))
    .sort((a, b) => b.pct.at(-1)! - a.pct.at(-1)!)
  const all = series.flatMap((s) => s.pct)
  const step = niceStep(Math.max(...all) - Math.min(...all))
  const low = Math.floor(Math.min(0, ...all) / step) * step
  const high = Math.ceil(Math.max(...all) / step) * step
  const yTicks: number[] = []
  for (let v = low; v <= high + 1e-9; v += step) yTicks.push(Math.round(v * 1000) / 1000)
  const xTicks = yearTicks(years)
  const rows = years.map((year, k) => {
    const row: Record<string, number> = { year }
    for (const s of series) row[s.name] = s.pct[k]
    return row
  })

  const chart = (
    <ChartContainer
      config={config}
      className="aspect-auto h-80 w-full"
      aria-label="Percent population change for Lebanon, Grafton County, New Hampshire, Hanover and Claremont"
    >
      <LineChart data={rows} margin={{ top: 12, right: 12, bottom: 0, left: 0 }}>
        <CartesianGrid vertical={false} />
        <XAxis
          dataKey="year"
          type="number"
          domain={[years[0], years.at(-1)!]}
          ticks={xTicks}
          axisLine={false}
          tickLine={false}
        />
        <YAxis
          domain={[low, high]}
          ticks={yTicks}
          tickFormatter={(v: number) =>
            `${Math.abs(v) < 1e-9 ? '0' : signed(v, step < 1 ? 1 : 0)}%`
          }
          axisLine={false}
          tickLine={false}
          width={44}
        />
        <ReferenceLine y={0} stroke="var(--border)" strokeWidth={1.6} />
        <Tooltip
          content={({ active, payload, label }) =>
            active && payload?.length ? (
              <TipBox
                title={String(label)}
                lines={[...payload]
                  .sort((a, b) => Number(b.value) - Number(a.value))
                  .map((p) => `${p.name}: ${signed(Number(p.value))}%`)}
              />
            ) : null
          }
        />
        {series.map((s) => (
          <Line
            key={s.name}
            type="linear"
            dataKey={s.name}
            stroke={COLORS[s.name]}
            strokeWidth={s.name === 'Lebanon' ? 3.5 : 2}
            strokeOpacity={s.name === 'Lebanon' ? 1 : 0.85}
            dot={{
              r: s.name === 'Lebanon' ? 3.5 : 2.5,
              fill: COLORS[s.name],
              stroke: COLORS[s.name],
            }}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ChartContainer>
  )

  return (
    <div className="min-w-0">
      <h3 className="text-xl font-semibold">Growth</h3>
      {chart}
      {allJumps.length > 0 && (
        // The note comes and goes with the start year. The longest one, hidden in the same
        // cell, holds its height, so the card does not jump while the slider moves.
        <div className="mt-3.5 grid text-sm text-muted-foreground">
          <p aria-hidden className="invisible col-start-1 row-start-1">
            {describeJumps(allJumps)}
          </p>
          {jumps.length > 0 && (
            <p data-testid="jumps-note" className="col-start-1 row-start-1">
              {describeJumps(jumps)}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
