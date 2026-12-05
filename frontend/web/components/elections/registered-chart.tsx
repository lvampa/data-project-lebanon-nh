'use client'
import Link from 'next/link'
import { Bar, BarChart, CartesianGrid, Cell, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import { ChartCard, EndLabels, TipBox } from '@/components/elections/chart-parts'
import { RAMP, count, electionId, electionName } from '@/lib/elections/turnout'
import type { CountedElection } from '@/lib/elections/types'

interface Props {
  elections: CountedElection[]
  selectedId: string
  onSelect: (id: string) => void
}

// Ward 1 at the bottom, in the brand's sequential blues.
const WARD_COLOR = [RAMP[4], RAMP[2], RAMP[1]]
const config: ChartConfig = {
  w1: { label: 'Ward 1', color: WARD_COLOR[0] },
  w2: { label: 'Ward 2', color: WARD_COLOR[1] },
  w3: { label: 'Ward 3', color: WARD_COLOR[2] },
}

// Names on each ward's checklist at every election, stacked. Click a column to select it.
export function RegisteredChart({ elections, selectedId, onSelect }: Props) {
  const rows = elections.map((election, k) => ({
    k,
    id: electionId(election),
    election,
    w1: election.wards[0].checklist,
    w2: election.wards[1].checklist,
    w3: election.wards[2].checklist,
  }))
  // A year is named once, on its first column, and only every other year.
  const yearLabels = rows.map(({ election }, k) => {
    const year = election.date.slice(0, 4)
    const previous = k > 0 ? rows[k - 1].election.date.slice(0, 4) : ''
    return year !== previous && (Number(year) - 2015) % 2 === 0 ? year : ''
  })
  const last = rows.at(-1)!
  const labels = [0, 1, 2].map((w) => {
    const below = last.election.wards.slice(0, w).reduce((sum, ward) => sum + ward.checklist, 0)
    return {
      value: below + last.election.wards[w].checklist / 2,
      text: `Ward ${w + 1}`,
      color: w === 0 ? WARD_COLOR[0] : RAMP[3],
    }
  })

  return (
    <ChartCard
      title="Registered voters over the years"
      sub="Voters on each ward's checklist at each election. Click a column to put it on the map."
      notes={
        <p>
          March sheets give &ldquo;registered voters&rdquo; and state sheets give &ldquo;names on
          checklist&rdquo;, so the counts can step between elections in the same year. Source:{' '}
          <Link href="/about#elections" className="underline underline-offset-4 hover:no-underline">
            City of Lebanon, City Clerk
          </Link>
          .
        </p>
      }
    >
      <ChartContainer
        config={config}
        className="aspect-auto h-72 w-full"
        aria-label="Registered voters by ward at each election, 2015 to 2026"
      >
        <BarChart
          data={rows}
          barCategoryGap={1}
          margin={{ top: 12, right: 70, bottom: 0, left: 0 }}
        >
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="k"
            interval={0}
            tickFormatter={(k: number) => yearLabels[k]}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            domain={[0, 12000]}
            ticks={[0, 3000, 6000, 9000, 12000]}
            tickFormatter={(v: number) => (v ? `${v / 1000}k` : '0')}
            axisLine={false}
            tickLine={false}
            width={48}
          />
          <Tooltip
            cursor={false}
            content={({ active, payload }) => {
              const row = active
                ? (payload?.[0]?.payload as (typeof rows)[number] | undefined)
                : undefined
              return row ? (
                <TipBox
                  title={electionName(row.election)}
                  lines={row.election.wards.map(
                    (w, i) => `Ward ${i + 1}: ${count(w.checklist)} on the checklist`,
                  )}
                />
              ) : null
            }}
          />
          {(['w1', 'w2', 'w3'] as const).map((key, w) => (
            <Bar
              key={key}
              dataKey={key}
              stackId="checklist"
              fill={WARD_COLOR[w]}
              isAnimationActive={false}
              className="cursor-pointer"
              onClick={(bar) =>
                onSelect((bar as unknown as { payload: { id: string } }).payload.id)
              }
            >
              {rows.map((row) => (
                <Cell
                  key={row.id}
                  fill={WARD_COLOR[w]}
                  fillOpacity={row.id === selectedId ? 1 : 0.8}
                  stroke={row.id === selectedId ? 'var(--foreground)' : 'none'}
                  strokeWidth={row.id === selectedId ? 2 : 0}
                />
              ))}
            </Bar>
          ))}
          <EndLabels labels={labels} />
        </BarChart>
      </ChartContainer>
    </ChartCard>
  )
}
