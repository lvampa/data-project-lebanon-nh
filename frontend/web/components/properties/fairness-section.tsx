'use client'
import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import { ChartCard, TipBox } from '@/components/elections/chart-parts'
import { Section } from '@/components/properties/section'
import { ASSESSOR, TAX_RATES } from '@/components/properties/sources'
import type { PropertiesSummary } from '@/lib/properties/types'
import { Await } from '@/components/data-status'
import type { DataState } from '@/components/use-data-file'

const config: ChartConfig = { count: { label: 'Sales', color: 'var(--chart-1)' } }

export function FairnessSection({ summary }: { summary: DataState<PropertiesSummary> }) {
  return (
    <Section
      id="fair"
      title="How Assessments Compare with Sale Prices"
      source={ASSESSOR}
      aboutNote={`Each sale is compared with the value the assessor gave that home. A ratio under 100% means the home was assessed below its sale price.`}
    >
      <Await states={[summary]} reserve="min-h-120">
        {([figures]) => <Figures summary={figures} />}
      </Await>
    </Section>
  )
}

function Figures({ summary }: { summary: PropertiesSummary }) {
  const { fairness } = summary
  const bands = fairness.bands.map((band) => ({ ...band, label: `${band.low}-${band.high}%` }))
  return (
    <>
      <p className="max-w-prose">
        Homes sold in the year before the revaluation are assessed at a median{' '}
        <b>{fairness.median_ratio}%</b> of their sale price ({fairness.sales} single-family sales,{' '}
        {fairness.period}).
      </p>
      <ChartCard title="Assessed Value Over Sale Price" sub="How many sales fall in each band.">
        <ChartContainer
          config={config}
          className="aspect-auto h-64 w-full"
          aria-label="Sales by assessed value over sale price"
        >
          <BarChart data={bands} margin={{ top: 12, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="label" axisLine={false} tickLine={false} interval="preserveStartEnd" />
            <YAxis axisLine={false} tickLine={false} width={36} />
            <Tooltip
              content={({ active, payload }) =>
                active && payload?.length ? (
                  <TipBox
                    title={String(payload[0].payload.label)}
                    lines={[`${payload[0].value} sales`]}
                  />
                ) : null
              }
            />
            <Bar
              dataKey="count"
              fill="var(--chart-1)"
              radius={[4, 4, 0, 0]}
              isAnimationActive={false}
            />
          </BarChart>
        </ChartContainer>
      </ChartCard>
      <p className="max-w-prose text-sm text-muted-foreground">
        If you think your assessment is wrong, you can ask the city for an abatement. See the{' '}
        <a
          href={TAX_RATES.href}
          className="font-medium text-primary underline underline-offset-4 hover:no-underline"
        >
          city&apos;s assessing page
        </a>
        .
      </p>
    </>
  )
}
