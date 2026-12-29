'use client'
import { CartesianGrid, Line, LineChart, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import { TipBox } from '@/components/elections/chart-parts'
import { COLORS } from '@/components/population/growth-chart'
import { count } from '@/lib/elections/turnout'
import { popFor, yearTicks, type Population } from '@/lib/population/population'

// Close enough in size to share one count axis. The county and the state are on growth only.
const TOWNS = ['Lebanon', 'Claremont', 'Hanover']

const townConfig: ChartConfig = Object.fromEntries(
  TOWNS.map((name) => [name, { label: name, color: COLORS[name] }]),
)

export function CountChart({ population, since }: { population: Population; since: number }) {
  const first = population.years.indexOf(since)
  const years = population.years.slice(first)
  const rows = years.map((year, k) => {
    const row: Record<string, number> = { year }
    for (const town of TOWNS) row[town] = popFor(population, town)[first + k]
    return row
  })
  return (
    <div className="min-w-0">
      <h3 className="text-xl font-semibold">Resident Count</h3>
      <ChartContainer
        config={townConfig}
        className="aspect-auto h-80 w-full"
        aria-label="Residents of Lebanon, Claremont and Hanover each year from the chosen year"
      >
        <LineChart data={rows} margin={{ top: 12, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="year"
            type="number"
            domain={[years[0], years.at(-1)!]}
            ticks={yearTicks(years)}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            domain={['auto', 'auto']}
            tickFormatter={(v: number) => count(v)}
            axisLine={false}
            tickLine={false}
            width={56}
          />
          <Tooltip
            content={({ active, payload, label }) =>
              active && payload?.length ? (
                <TipBox
                  title={String(label)}
                  lines={[...payload]
                    .sort((a, b) => Number(b.value) - Number(a.value))
                    .map((p) => `${p.name}: ${count(Number(p.value))}`)}
                />
              ) : null
            }
          />
          {TOWNS.map((town) => (
            <Line
              key={town}
              type="linear"
              dataKey={town}
              stroke={COLORS[town]}
              strokeWidth={town === 'Lebanon' ? 3.5 : 2}
              dot={{ r: town === 'Lebanon' ? 3.5 : 2.5, fill: COLORS[town], stroke: COLORS[town] }}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ChartContainer>
    </div>
  )
}
