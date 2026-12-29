import type { ReactNode } from 'react'

// The box around one headline figure.
export function StatTile({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={label} className="rounded-2xl bg-accent p-6">
      {children}
    </div>
  )
}
