'use client'
import { usePlotArea, useYAxisScale } from 'recharts'
import type { ReactNode } from 'react'

// A card for one chart: a title, a line under it, the chart, and the notes.
export function ChartCard({
  title,
  sub,
  children,
  notes,
  className,
}: {
  title: string
  sub?: string
  children: ReactNode
  notes?: ReactNode
  className?: string
}) {
  return (
    <section
      className={`rounded-xl border border-border bg-card p-4.5 shadow-md ${className ?? ''}`}
    >
      <h2 className="text-xl font-semibold">{title}</h2>
      {sub && <p className="mb-2 text-sm text-muted-foreground">{sub}</p>}
      {children}
      {notes && <div className="mt-3.5 text-sm text-muted-foreground">{notes}</div>}
    </section>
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

export interface DotProps {
  cx?: number
  cy?: number
  index?: number
  value?: unknown
}
