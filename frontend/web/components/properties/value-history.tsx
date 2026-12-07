'use client'
import { CartesianGrid, Line, LineChart, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartContainer, type ChartConfig } from '@project/ui/components/ui/chart'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { TipBox } from '@/components/elections/chart-parts'
import { money } from '@/lib/properties/format'

const config: ChartConfig = { total: { label: 'Assessed value', color: 'var(--chart-1)' } }

// The assessed value each year, newest first in the table.
export function ValueHistory({ history }: { history: { year: number; total: number }[] }) {
  const byYear = [...history].sort((a, b) => a.year - b.year)
  return (
    <div className="flex flex-col gap-3">
      {byYear.length > 1 && (
        <ChartContainer
          config={config}
          className="aspect-auto h-48 w-full"
          aria-label="Assessed value by year"
        >
          <LineChart data={byYear} margin={{ top: 12, right: 16, bottom: 0, left: 0 }}>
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
              tickFormatter={(v: number) => `$${Math.round(v / 1000)}k`}
              axisLine={false}
              tickLine={false}
              width={48}
            />
            <Tooltip
              content={({ active, payload, label }) =>
                active && payload?.length ? (
                  <TipBox title={String(label)} lines={[money(Number(payload[0].value))]} />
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
      )}
      <Table className="tabular-nums">
        <TableHeader>
          <TableRow>
            <TableHead>Year</TableHead>
            <TableHead className="text-right">Assessed value</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {[...byYear].reverse().map((row) => (
            <TableRow key={row.year}>
              <TableCell>{row.year}</TableCell>
              <TableCell className="text-right">{money(row.total)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
