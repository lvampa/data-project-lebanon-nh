'use client'
import { useIsPhone } from '@/components/use-is-phone'
import { CartesianGrid, Line, LineChart, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import {
  ChartCard,
  EndLabels,
  PhoneLegend,
  TipBox,
  type DotProps,
} from '@/components/charts/chart-parts'
import { popFor, type Population } from '@/lib/population/population'
import { cityTotals } from '@/lib/elections/turnout'
import type { CountedElection } from '@/lib/elections/types'
import { count, percent } from '@/lib/format'

const config: ChartConfig = {
  residents: { label: 'Residents', color: 'var(--chart-1)' },
  registered: { label: 'Registered voters', color: 'var(--chart-2)' },
}
const LAST_YEAR = 2026

interface Row {
  year: number
  residents: number | null
  registered: number | null
  preliminary: boolean
  share: number | null
}

// One registered-voter count a year, from the March city election, which is held every year and
// always reports "Number of Registered Voters". State elections report "names on checklist", a
// different count, so they are left out. There is no 2026 estimate of residents yet, so that line
// stops at 2025 and leaves a gap.
export function RegisteredVsResidents({
  population,
  elections,
}: {
  population: Population
  elections: CountedElection[]
}) {
  const isPhone = useIsPhone()
  const residents = popFor(population, 'Lebanon')
  const registered = new Map(
    elections
      .filter((e) => e.kind === 'city')
      .map((e) => [
        Number(e.date.slice(0, 4)),
        { n: cityTotals(e).checklist, preliminary: !!e.preliminary },
      ]),
  )
  const rows: Row[] = []
  for (let year = population.years[0]; year <= LAST_YEAR; year++) {
    const people = residents[year - population.years[0]] ?? null
    const voters = registered.get(year)
    rows.push({
      year,
      residents: people,
      registered: voters?.n ?? null,
      preliminary: !!voters?.preliminary,
      share: people != null && voters ? voters.n / people : null,
    })
  }
  const lastOf = (key: 'residents' | 'registered') => rows.filter((r) => r[key] != null).at(-1)!
  const top = Math.max(
    ...rows.flatMap((r) => [r.residents, r.registered]).filter((v): v is number => v != null),
  )
  const high = Math.ceil(top / 4000) * 4000
  const yTicks = Array.from({ length: high / 4000 + 1 }, (_, i) => i * 4000)
  const xTicks = rows
    .map((r) => r.year)
    .filter((y, k, all) => (k % 3 === 0 && all.length - 1 - k >= 3) || k === all.length - 1)
  // The end year is in each label, since the two lines end in different years.
  const labels = (['residents', 'registered'] as const).map((key) => {
    const last = lastOf(key)
    return {
      value: last[key]!,
      text: `${key === 'residents' ? 'Residents' : 'Registered voters'} ${count(last[key]!)} (${last.year})`,
      color: key === 'residents' ? 'var(--chart-1)' : 'var(--chart-2)',
    }
  })

  const dotFor = (key: 'residents' | 'registered', color: string) =>
    function RegisteredDot({ cx, cy, index, value, ...rest }: DotProps & { payload?: Row }) {
      if (cx == null || cy == null || value == null) return <g key={`${key}${index}`} />
      const hollow = key === 'registered' && rest.payload?.preliminary
      return (
        <circle
          key={`${key}${index}`}
          cx={cx}
          cy={cy}
          r={3.5}
          fill={hollow ? 'var(--card)' : color}
          stroke={color}
          strokeWidth={2}
          data-series={key}
          data-hollow={hollow ? '' : undefined}
        />
      )
    }

  return (
    <ChartCard
      level={3}
      title="Registered Voters vs. Residents"
      notes={
        <p>
          Registered voters are the March city election&apos;s count. The checklist rises and falls
          as voters register and inactive names are removed, so a change is not a population change.
          Residents are U.S. Census Bureau estimates.
        </p>
      }
    >
      <ChartContainer
        config={config}
        className="aspect-auto h-80 w-full"
        aria-label="Registered voters and residents in Lebanon"
      >
        <LineChart data={rows} margin={{ top: 12, right: isPhone ? 12 : 160, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="year"
            type="number"
            domain={[rows[0].year, LAST_YEAR]}
            ticks={xTicks}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            domain={[0, high]}
            ticks={yTicks}
            tickFormatter={(v: number) => (v ? `${v / 1000}k` : '0')}
            axisLine={false}
            tickLine={false}
            width={44}
          />
          <Tooltip
            content={({ active, payload }) => {
              const row = active ? (payload?.[0]?.payload as Row | undefined) : undefined
              if (!row) return null
              return (
                <TipBox
                  title={String(row.year)}
                  lines={[
                    row.residents != null
                      ? `Residents: ${count(row.residents)}`
                      : 'Residents: no estimate yet',
                    row.registered != null
                      ? `Registered voters: ${count(row.registered)}${row.preliminary ? ' (preliminary)' : ''}`
                      : '',
                    row.share != null
                      ? `Registered as a share of residents: ${percent(row.share)}`
                      : '',
                  ].filter(Boolean)}
                />
              )
            }}
          />
          <Line
            type="linear"
            dataKey="residents"
            stroke="var(--chart-1)"
            strokeWidth={2.5}
            dot={dotFor('residents', 'var(--chart-1)')}
            activeDot={{ r: 5 }}
            isAnimationActive={false}
          />
          <Line
            type="linear"
            dataKey="registered"
            stroke="var(--chart-2)"
            strokeWidth={2.5}
            dot={dotFor('registered', 'var(--chart-2)')}
            activeDot={{ r: 5 }}
            isAnimationActive={false}
          />
          {!isPhone && <EndLabels labels={labels} />}
        </LineChart>
      </ChartContainer>
      {isPhone && <PhoneLegend labels={labels} />}
    </ChartCard>
  )
}
