import Link from 'next/link'
import type { ReactNode } from 'react'

// The top of a Government page: the section's eyebrow, the title and one line on what the page
// shows. Under the section, the eyebrow links back to its index.
export function PageHeader({
  title,
  lede,
  index,
}: {
  title: string
  lede: ReactNode
  index?: boolean
}) {
  return (
    <header>
      <p className="eyebrow">
        {index ? (
          'Government'
        ) : (
          <Link href="/government" className="underline-offset-4 hover:underline">
            Government
          </Link>
        )}
      </p>
      <h1 className="mt-1.5 text-display-2">{title}</h1>
      <p className="mt-2 max-w-prose text-muted-foreground">{lede}</p>
    </header>
  )
}
