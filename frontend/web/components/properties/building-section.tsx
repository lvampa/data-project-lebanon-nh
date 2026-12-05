'use client'
import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { ChartCard, TipBox } from '@/components/elections/chart-parts'
import { SampleBadge } from '@/components/properties/sample-badge'
import { money } from '@/lib/properties/format'
import {
  SAMPLE_HOUSING_BY_SIZE,
  SAMPLE_PERMITS_BY_YEAR,
  SAMPLE_RECENT_PERMITS,
} from '@/lib/properties/stub'

const TYPES = ['residential', 'commercial', 'demolition', 'solar', 'other'] as const
const config: ChartConfig = Object.fromEntries(
  TYPES.map((type, i) => [
    type,
    { label: type[0].toUpperCase() + type.slice(1), color: `var(--chart-${i + 1})` },
  ]),
)

// "What's being built", from sample data until the permit export exists.
export function BuildingSection() {
  const years = SAMPLE_PERMITS_BY_YEAR.years.map((y) => ({ year: y.year, ...y.by_type }))
  return (
    <section aria-labelledby="building-heading" className="flex flex-col gap-4">
      <div>
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 id="building-heading" className="text-display-3">
            What&apos;s being built
          </h2>
          <SampleBadge />
        </div>
        <p className="mt-1 max-w-prose text-sm text-muted-foreground">
          Every number in this section is made up to show the layout. Permit records will replace
          them.
        </p>
      </div>
      <ChartCard title="Permits by year" sub="By type of permit.">
        <ChartContainer
          config={config}
          className="aspect-auto h-64 w-full"
          aria-label="Sample permits by year and type"
        >
          <BarChart data={years} margin={{ top: 12, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="year" axisLine={false} tickLine={false} />
            <YAxis axisLine={false} tickLine={false} width={36} />
            <Tooltip
              content={({ active, payload, label }) =>
                active && payload?.length ? (
                  <TipBox
                    title={String(label)}
                    lines={payload.map((p) => `${config[String(p.dataKey)]?.label}: ${p.value}`)}
                  />
                ) : null
              }
            />
            {TYPES.map((type, i) => (
              <Bar
                key={type}
                dataKey={type}
                stackId="permits"
                fill={`var(--chart-${i + 1})`}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ChartContainer>
        <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {TYPES.map((type, i) => (
            <li key={type} className="flex items-center gap-1.5">
              <span
                aria-hidden
                className="size-2.5 rounded-xs"
                style={{ background: `var(--chart-${i + 1})` }}
              />
              {config[type].label}
            </li>
          ))}
        </ul>
      </ChartCard>
      <Table className="tabular-nums">
        <TableHeader>
          <TableRow>
            <TableHead>Housing units by building size</TableHead>
            <TableHead className="text-right">Units</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {SAMPLE_HOUSING_BY_SIZE.map((row) => (
            <TableRow key={row.size}>
              <TableCell>{row.size}</TableCell>
              <TableCell className="text-right">{row.units}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <Table className="tabular-nums">
        <TableHeader>
          <TableRow>
            <TableHead>Latest permits</TableHead>
            <TableHead>Issued</TableHead>
            <TableHead className="text-right">Value</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {SAMPLE_RECENT_PERMITS.map((permit) => (
            <TableRow key={permit.permit_number}>
              <TableCell>
                {permit.type}, {permit.description}, {permit.location}
              </TableCell>
              <TableCell>{permit.issued}</TableCell>
              <TableCell className="text-right">
                {permit.value === null ? null : money(permit.value)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </section>
  )
}
