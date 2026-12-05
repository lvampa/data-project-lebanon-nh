'use client'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, LabelList, Tooltip, XAxis, YAxis } from 'recharts'
import { Tabs } from '@project/ui/components/ui/tabs'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import { ChartCard, TipBox } from '@/components/elections/chart-parts'
import { Section } from '@/components/properties/section'
import { ASSESSOR } from '@/components/properties/sources'
import { money } from '@/lib/properties/format'
import type { PropertiesSummary, SaleFilter } from '@/lib/properties/types'

const FILTERS: { id: SaleFilter; label: string }[] = [
  { id: 'single_family', label: 'Single-family' },
  { id: 'condo', label: 'Condo' },
  { id: 'all', label: 'All' },
]
const config: ChartConfig = { median: { label: 'Median sale price', color: 'var(--chart-1)' } }

export function SalesSection({ summary }: { summary: PropertiesSummary }) {
  const [filter, setFilter] = useState<SaleFilter>('single_family')
  const years = summary.sales[filter]
  return (
    <Section
      id="sales"
      title="What homes sell for"
      source={ASSESSOR}
      aboutNote="Each bar is the median sale price recorded in the assessor's database for that year. The number over each bar is how many sales it covers."
    >
      <Tabs
        variant="pill"
        items={FILTERS}
        value={filter}
        onChange={(id) => setFilter(id as SaleFilter)}
      />
      <ChartCard
        title="Median sale price by year"
        sub="The number over each bar is the sales that year."
      >
        <ChartContainer
          config={config}
          className="aspect-auto h-72 w-full"
          aria-label="Median sale price by year"
        >
          <BarChart data={years} margin={{ top: 20, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="year" axisLine={false} tickLine={false} interval="preserveStartEnd" />
            <YAxis
              tickFormatter={(v: number) => `$${Math.round(v / 1000)}k`}
              axisLine={false}
              tickLine={false}
              width={48}
            />
            <Tooltip
              content={({ active, payload }) =>
                active && payload?.length ? (
                  <TipBox
                    title={String(payload[0].payload.year)}
                    lines={[
                      `Median ${money(Number(payload[0].value))}`,
                      `${payload[0].payload.count} sales`,
                    ]}
                  />
                ) : null
              }
            />
            <Bar
              dataKey="median"
              fill="var(--chart-1)"
              radius={[4, 4, 0, 0]}
              isAnimationActive={false}
            >
              <LabelList dataKey="count" position="top" className="fill-muted-foreground text-xs" />
            </Bar>
          </BarChart>
        </ChartContainer>
      </ChartCard>
    </Section>
  )
}
