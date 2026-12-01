'use client'
import { Area, AreaChart, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import { count } from '@/lib/elections/turnout'

const config: ChartConfig = { people: { label: 'Residents', color: 'var(--chart-1)' } }

interface Props {
  values: number[]
  years: number[]
  since: number
}

// The headline: how many people live in Lebanon, and how that has changed since the chosen year,
// with a sparkline scaled to the chosen years.
export function PopulationTile({ values, years, since }: Props) {
  const first = years.indexOf(since)
  const shown = values.slice(first)
  const now = values.at(-1)!
  const change = (now / values[first] - 1) * 100
  const delta = now - values[first]
  const low = Math.min(...shown)
  const high = Math.max(...shown)
  const pad = (high - low) * 0.15 || 50
  const last = shown.length - 1
  const rows = shown.map((people, k) => ({ k, people, year: years[first + k] }))
  const up = change >= 0

  return (
    <div className="grid gap-2 rounded-2xl bg-accent p-6 md:grid-cols-2 md:items-center md:gap-x-8">
      <div>
        <span className="text-display-1 tabular-nums">{count(now)}</span>
        <p className="mt-1.5 text-lg">
          people lived in Lebanon in {years.at(-1)},{' '}
          <span className={`font-semibold ${up ? 'text-chart-4' : 'text-chart-2'}`}>
            {up ? 'up' : 'down'} {Math.abs(change).toFixed(1)}%
          </span>{' '}
          since {since}, {up ? 'a gain of' : 'a loss of'} {count(Math.abs(delta))} residents.
        </p>
        <span className="text-xs text-muted-foreground">
          U.S. Census Bureau estimates, July 1 of each year
        </span>
      </div>
      <ChartContainer
        config={config}
        className="aspect-auto h-28 w-full"
        aria-label="Lebanon population over the chosen years"
      >
        <AreaChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
          <YAxis hide domain={[low - pad, high + pad]} />
          <XAxis
            dataKey="k"
            type="number"
            domain={[0, last]}
            ticks={[0, last]}
            height={22}
            axisLine={false}
            tickLine={false}
            tick={(props: {
              x?: number | string
              y?: number | string
              payload?: { value: number }
            }) => (
              <text
                key={props.payload?.value}
                x={props.x}
                y={Number(props.y) + 8}
                textAnchor={props.payload?.value === 0 ? 'start' : 'end'}
                className="fill-muted-foreground"
                fontSize={11}
                fontWeight={500}
              >
                {props.payload?.value === 0
                  ? `${since} · ${count(shown[0])}`
                  : `${years.at(-1)} · ${count(shown[last])}`}
              </text>
            )}
          />
          <Area
            type="linear"
            dataKey="people"
            stroke="var(--chart-1)"
            strokeWidth={2.5}
            fill="var(--chart-1)"
            fillOpacity={0.12}
            isAnimationActive={false}
            dot={{ r: 2.5, fill: 'var(--chart-1)', stroke: 'var(--chart-1)' }}
          />
        </AreaChart>
      </ChartContainer>
    </div>
  )
}
