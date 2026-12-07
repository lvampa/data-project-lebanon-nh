'use client'
import Link from 'next/link'
import { CartesianGrid, Line, LineChart, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import { ChartCard, EndLabels, TipBox, type DotProps } from '@/components/elections/chart-parts'
import {
  KIND_COLOR,
  KIND_LABEL,
  cityTotals,
  electionId,
  electionName,
  percent,
} from '@/lib/elections/turnout'
import type { CountedElection, ElectionKind } from '@/lib/elections/types'

interface Props {
  elections: CountedElection[]
  selectedId: string
  onSelect: (id: string) => void
}

interface Row {
  id: string
  ts: number
  election: CountedElection
  rate: number
  [kind: string]: unknown
}

const KINDS: ElectionKind[] = ['general', 'presidential', 'primary', 'city']
const config: ChartConfig = Object.fromEntries(
  KINDS.map((kind) => [kind, { label: KIND_LABEL[kind], color: KIND_COLOR[kind] }]),
)
const START = Date.parse('2015-01-01')
const END = Date.parse('2027-01-01')
const YEAR_TICKS = [2015, 2017, 2019, 2021, 2023, 2025].map((yr) => Date.parse(`${yr}-07-01`))

// Turnout in every election, one line for each kind of election, since a March city election
// draws far fewer voters than a November one. A hollow point is a preliminary result.
export function TurnoutChart({ elections, selectedId, onSelect }: Props) {
  const rows: Row[] = elections.map((election) => {
    const rate = cityTotals(election).rate
    return {
      id: electionId(election),
      ts: Date.parse(election.date),
      election,
      rate,
      [election.kind]: rate,
    }
  })
  const kinds = KINDS.filter((kind) => rows.some((row) => row.election.kind === kind))

  const dotFor = (kind: ElectionKind) =>
    function TurnoutDot({ cx, cy, index, value, ...rest }: DotProps & { payload?: Row }) {
      const row = rest.payload
      if (cx == null || cy == null || value == null || !row) return <g key={`${kind}${index}`} />
      const on = row.id === selectedId
      return (
        <circle
          key={row.id}
          cx={cx}
          cy={cy}
          r={on ? 7 : 4.5}
          fill={row.election.preliminary ? 'var(--card)' : KIND_COLOR[kind]}
          stroke={on ? 'var(--foreground)' : KIND_COLOR[kind]}
          strokeWidth={on ? 2.5 : 2}
          className="cursor-pointer"
          data-election={row.id}
          onClick={() => onSelect(row.id)}
        />
      )
    }

  const labels = kinds.map((kind) => {
    const last = rows.filter((row) => row.election.kind === kind).at(-1)!
    return { value: last.rate, text: KIND_LABEL[kind], color: KIND_COLOR[kind] }
  })

  return (
    <ChartCard
      title="Turnout over the years"
      sub="Ballots cast as a share of voters on the checklist, citywide. Click a point to put it on the map."
      notes={
        <p>
          Hollow points are preliminary results. Source:{' '}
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
        aria-label="Turnout by election, 2015 to 2026"
      >
        <LineChart data={rows} margin={{ top: 12, right: 120, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="ts"
            type="number"
            scale="time"
            domain={[START, END]}
            ticks={YEAR_TICKS}
            tickFormatter={(ts: number) => String(new Date(ts).getUTCFullYear())}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            domain={[0, 1]}
            ticks={[0, 0.25, 0.5, 0.75, 1]}
            tickFormatter={(v: number) => `${Math.round(v * 100)}%`}
            axisLine={false}
            tickLine={false}
            width={40}
          />
          <Tooltip
            cursor={false}
            content={({ active, payload }) => {
              const row = active ? (payload?.[0]?.payload as Row | undefined) : undefined
              return row ? (
                <TipBox
                  title={electionName(row.election)}
                  lines={[percent(row.rate) + (row.election.preliminary ? ' (preliminary)' : '')]}
                />
              ) : null
            }}
          />
          {kinds.map((kind) => (
            <Line
              key={kind}
              type="linear"
              dataKey={kind}
              stroke={KIND_COLOR[kind]}
              strokeWidth={2.5}
              connectNulls
              dot={dotFor(kind)}
              activeDot={false}
              isAnimationActive={false}
            />
          ))}
          <EndLabels labels={labels} gap={14} />
        </LineChart>
      </ChartContainer>
    </ChartCard>
  )
}
