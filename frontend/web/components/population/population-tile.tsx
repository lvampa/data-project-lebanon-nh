import type { ReactNode } from 'react'
import { StatTile } from '@/components/stat-tile'

// One headline figure: what it is, the number, and a line under it.
export function PopulationTile({
  title,
  value,
  children,
}: {
  title: string
  value: ReactNode
  children: ReactNode
}) {
  return (
    <StatTile label={title}>
      <p className="text-sm font-medium">{title}</p>
      <p className="mt-1 text-display-1 tabular-nums">{value}</p>
      <p className="mt-1.5 text-sm text-muted-foreground">{children}</p>
    </StatTile>
  )
}
