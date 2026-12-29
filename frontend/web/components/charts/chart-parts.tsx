'use client'
import { usePlotArea, useYAxisScale } from 'recharts'
import type { ReactNode } from 'react'
import { cn } from '@project/ui/lib/utils'
import { Panel } from '@/components/panel'

// A card for one chart: a title, a line under it, the chart, and the notes.
export function ChartCard({
  title,
  sub,
  children,
  notes,
  className,
  level = 2,
}: {
  title: string
  sub?: string
  children: ReactNode
  notes?: ReactNode
  className?: string
  // 3 when the card sits inside a page section that has its own heading.
  level?: 2 | 3
}) {
  const Heading = level === 2 ? 'h2' : 'h3'
  return (
    <Panel as="section" className={cn('p-4.5', className)}>
      <Heading className="text-xl font-semibold">{title}</Heading>
      {sub && <p className="mb-2 text-sm text-muted-foreground">{sub}</p>}
      {children}
      {notes && <div className="mt-3.5 text-sm text-muted-foreground">{notes}</div>}
    </Panel>
  )
}

// A tooltip in the site's card style: a title and one line each.
export function TipBox({ title, lines }: { title: string; lines: string[] }) {
  return (
    <div className="rounded-lg border border-border bg-card px-2.5 py-2 text-sm text-foreground shadow-md">
      <b className="block font-semibold">{title}</b>
      {lines.map((line) => (
        <div key={line}>{line}</div>
      ))}
    </div>
  )
}

export interface EndLabel {
  // Where the label's line ends, in the chart's own values.
  value: number
  text: string
  color: string
}

// Direct labels at the right edge of the plot, level with each line's last point and nudged
// apart so they never overlap. A chart child: it reads the chart's own scale.
export function EndLabels({ labels, gap = 15 }: { labels: EndLabel[]; gap?: number }) {
  const scale = useYAxisScale()
  const area = usePlotArea()
  if (!scale || !area) return null
  const used: number[] = []
  return (
    <g>
      {labels.map((label) => {
        let y = Number(scale(label.value))
        for (const u of used) if (Math.abs(u - y) < gap) y = u + gap
        used.push(y)
        return (
          <text
            key={label.text}
            x={area.x + area.width + 10}
            y={y + 4}
            fill={label.color}
            fontSize={12}
            fontWeight={600}
          >
            {label.text}
          </text>
        )
      })}
    </g>
  )
}

// On a phone there is no room for labels beside the plot, so they go under it.
export function PhoneLegend({ labels }: { labels: Pick<EndLabel, 'text' | 'color'>[] }) {
  return (
    <ul aria-label="Legend" className="m-0 mt-2 flex list-none flex-wrap gap-x-4 gap-y-1 p-0">
      {labels.map((label) => (
        <li key={label.text} className="flex items-center gap-1.5 text-xs font-semibold">
          <span
            aria-hidden
            className="size-2.5 shrink-0 rounded-xs"
            style={{ background: label.color }}
          />
          {label.text}
        </li>
      ))}
    </ul>
  )
}

export interface DotProps {
  cx?: number
  cy?: number
  index?: number
  value?: unknown
}
