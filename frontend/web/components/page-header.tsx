import Link from 'next/link'
import type { ReactNode } from 'react'

// The top of a page: an eyebrow, the title and one line on what the page shows. With an
// `eyebrowHref`, the eyebrow links back to the section's index.
export function PageHeader({
  eyebrow,
  eyebrowHref,
  title,
  badge,
  lede,
  children,
}: {
  eyebrow: string
  eyebrowHref?: string
  title: string
  badge?: ReactNode
  lede?: ReactNode
  children?: ReactNode
}) {
  return (
    <header>
      <p className="eyebrow">
        {eyebrowHref ? (
          <Link href={eyebrowHref} className="underline-offset-4 hover:underline">
            {eyebrow}
          </Link>
        ) : (
          eyebrow
        )}
      </p>
      {badge ? (
        <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
          <h1 className="text-display-2">{title}</h1>
          {badge}
        </div>
      ) : (
        <h1 className="mt-1.5 text-display-2">{title}</h1>
      )}
      {lede && <p className="mt-2 max-w-prose text-muted-foreground">{lede}</p>}
      {children}
    </header>
  )
}
