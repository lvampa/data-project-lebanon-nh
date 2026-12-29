'use client'
import { useIsPhone } from '@/components/use-is-phone'
import { CLERK_RESULTS } from '@/lib/elections/clerk'
import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import { ChartCard, EndLabels, PhoneLegend, TipBox } from '@/components/charts/chart-parts'
import { RAMP, electionId, electionName } from '@/lib/elections/turnout'
import type { CountedElection } from '@/lib/elections/types'
import { count } from '@/lib/format'

interface Props {
  elections: CountedElection[]
}

// Ward 1 at the bottom, in the brand's sequential blues.
const WARD_COLOR = [RAMP[4], RAMP[2], RAMP[1]]
const config: ChartConfig = {
  w1: { label: 'Ward 1', color: WARD_COLOR[0] },
  w2: { label: 'Ward 2', color: WARD_COLOR[1] },
  w3: { label: 'Ward 3', color: WARD_COLOR[2] },
}

// Names on each ward's checklist at every election, stacked.
export function RegisteredChart({ elections }: Props) {
  const isPhone = useIsPhone()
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
      level={3}
      title="Registered Voters by Ward"
      sub="Registered voters in each ward at each election."
      notes={
        <p>
          Counts can step between elections in the same year, because March and state sheets count
          the checklist differently. Source:{' '}
          <a href={CLERK_RESULTS.href} className="underline underline-offset-4 hover:no-underline">
            City of Lebanon, City Clerk
          </a>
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
          margin={{ top: 12, right: isPhone ? 12 : 70, bottom: 0, left: 0 }}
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
            />
          ))}
          {!isPhone && <EndLabels labels={labels} />}
        </BarChart>
      </ChartContainer>
      {isPhone && <PhoneLegend labels={labels} />}
    </ChartCard>
  )
}
