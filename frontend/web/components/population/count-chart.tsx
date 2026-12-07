'use client'
import { CartesianGrid, Line, LineChart, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import { ChartCard, TipBox } from '@/components/elections/chart-parts'
import { count } from '@/lib/elections/turnout'
import { yearTicks } from '@/lib/population/population'

const config: ChartConfig = { people: { label: 'Residents', color: 'var(--chart-1)' } }

interface Props {
  values: number[]
  years: number[]
  since: number
}

// Lebanon's residents each year from the chosen one on, with the y axis fitted to those years.
export function CountChart({ values, years, since }: Props) {
  const first = years.indexOf(since)
  const rows = years.slice(first).map((year, k) => ({ year, people: values[first + k] }))
  const shown = years.slice(first)

  return (
    <ChartCard title={`Residents, ${since} to ${years.at(-1)}`}>
      <ChartContainer
        config={config}
        className="aspect-auto h-80 w-full"
        aria-label="Lebanon residents each year from the chosen year"
      >
        <LineChart data={rows} margin={{ top: 12, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="year"
            type="number"
            domain={[shown[0], shown.at(-1)!]}
            ticks={yearTicks(shown)}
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
                  lines={[`Residents: ${count(Number(payload[0].value))}`]}
                />
              ) : null
            }
          />
          <Line
            type="linear"
            dataKey="people"
            stroke="var(--chart-1)"
            strokeWidth={2.5}
            dot={{ r: 3.5, fill: 'var(--chart-1)', stroke: 'var(--chart-1)' }}
            isAnimationActive={false}
          />
        </LineChart>
      </ChartContainer>
    </ChartCard>
  )
}
