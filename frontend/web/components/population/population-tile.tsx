import type { ReactNode } from 'react'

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
    <div role="group" aria-label={title} className="rounded-2xl bg-accent p-6">
      <p className="text-sm font-medium">{title}</p>
      <p className="mt-1 text-display-1 tabular-nums">{value}</p>
      <p className="mt-1.5 text-sm text-muted-foreground">{children}</p>
    </div>
  )
}
