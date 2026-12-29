'use client'
import { useState } from 'react'
import { CartesianGrid, Line, LineChart, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import { Input } from '@project/ui/components/ui/input'
import { ChartCard, TipBox } from '@/components/charts/chart-parts'
import { Section } from '@/components/properties/section'
import { TAX_RATES } from '@/components/properties/sources'
import { latestRate, taxEstimate } from '@/lib/properties/format'
import type { PropertiesSummary, TaxRate } from '@/lib/properties/types'
import { Await } from '@/components/data-status'
import type { DataState } from '@/components/use-data-file'
import { Panel } from '@/components/panel'
import { dollars } from '@/lib/format'

const PARTS: { key: 'city' | 'local_school' | 'state_school' | 'county'; label: string }[] = [
  { key: 'city', label: 'City' },
  { key: 'local_school', label: 'Local school' },
  { key: 'state_school', label: 'State school' },
  { key: 'county', label: 'County' },
]
const SERIES = ['bg-chart-1', 'bg-chart-2', 'bg-chart-3', 'bg-chart-4']
const config: ChartConfig = { total: { label: 'Total rate', color: 'var(--chart-1)' } }

// The latest rate split by who gets it, as one bar with a label for each part.
function RateBar({ rate }: { rate: TaxRate }) {
  return (
    <div>
      <div
        role="img"
        aria-label="The rate by who it pays for"
        className="flex h-7 overflow-hidden rounded-md"
      >
        {PARTS.map((part, i) => (
          <div
            key={part.key}
            className={SERIES[i]}
            style={{ width: `${(rate[part.key] / rate.total) * 100}%` }}
          />
        ))}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
        {PARTS.map((part, i) => (
          <li key={part.key} className="flex items-center gap-1.5">
            <span aria-hidden className={`size-2.5 rounded-xs ${SERIES[i]}`} />
            {part.label}{' '}
            <span className="tabular-nums text-muted-foreground">${rate[part.key].toFixed(2)}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function RateChart({ rates }: { rates: TaxRate[] }) {
  return (
    <ChartCard
      title="Total Rate by Year"
      sub="Per $1,000 of assessed value. The scale does not start at zero."
    >
      <ChartContainer
        config={config}
        className="aspect-auto h-64 w-full"
        aria-label="Total tax rate by year"
      >
        <LineChart data={rates} margin={{ top: 12, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis
            dataKey="year"
            type="number"
            domain={['dataMin', 'dataMax']}
            tickCount={5}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            domain={['auto', 'auto']}
            tickFormatter={(v: number) => `$${v}`}
            axisLine={false}
            tickLine={false}
            width={44}
          />
          <Tooltip
            content={({ active, payload, label }) =>
              active && payload?.length ? (
                <TipBox
                  title={String(label)}
                  lines={[`$${Number(payload[0].value).toFixed(2)} per $1,000`]}
                />
              ) : null
            }
          />
          <Line
            type="linear"
            dataKey="total"
            stroke="var(--chart-1)"
            strokeWidth={2.5}
            dot={{ r: 3, fill: 'var(--chart-1)', stroke: 'var(--chart-1)' }}
            isAnimationActive={false}
          />
        </LineChart>
      </ChartContainer>
    </ChartCard>
  )
}

function Estimator({ rate, start }: { rate: TaxRate; start: number }) {
  const [text, setText] = useState(String(start))
  const assessed = Number(text.replace(/[^0-9.]/g, ''))
  return (
    <Panel className="flex flex-col gap-2 p-4.5">
      <label htmlFor="assessed-value" className="text-base font-semibold">
        Assessed value
      </label>
      <Input
        id="assessed-value"
        inputMode="numeric"
        value={text}
        className="max-w-48"
        onChange={(e) => setText(e.target.value)}
      />
      <p role="status" className="text-sm">
        {assessed > 0
          ? `About ${dollars(taxEstimate(assessed, rate.total))} a year at the ${rate.year} rate.`
          : 'Type a value to see an estimate.'}
      </p>
    </Panel>
  )
}

export function TaxSection({ summary }: { summary: DataState<PropertiesSummary> }) {
  return (
    <Section
      id="tax"
      title="Your Tax Bill"
      sub="Tax is the assessed value divided by 1,000, times the rate."
      source={TAX_RATES}
      aboutNote="Rates are from the city's published tax rate table. The estimate uses the latest total rate, rounded to the dollar. It is not a bill."
    >
      <Await states={[summary]} reserve="min-h-170">
        {([figures]) => {
          const rate = latestRate(figures.tax_rates)
          return rate ? (
            <TaxFigures summary={figures} rate={rate} />
          ) : (
            <p>No tax rates are published yet.</p>
          )
        }}
      </Await>
    </Section>
  )
}

export function TaxFigures({ summary, rate }: { summary: PropertiesSummary; rate: TaxRate }) {
  return (
    <div className="flex flex-col gap-4">
      <p>
        <span className="text-display-2 tabular-nums">${rate.total.toFixed(2)}</span>{' '}
        <span className="text-muted-foreground">per $1,000, {rate.year}</span>
      </p>
      <RateBar rate={rate} />
      <p className="max-w-prose text-sm text-muted-foreground">
        A lower rate after a revaluation does not mean a lower bill, because the assessed value
        changes too.
      </p>
      <Estimator rate={rate} start={summary.median_home.value} />
      <RateChart rates={summary.tax_rates} />
    </div>
  )
}
