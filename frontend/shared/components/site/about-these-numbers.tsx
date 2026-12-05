import Link from 'next/link'
import type { ReactNode } from 'react'

export type DataSource = { name: string; href: string }

const linkClass = 'font-medium text-primary underline underline-offset-4 hover:no-underline'

// The fold-out under a page's figures that says how they are counted. It ends with where they
// come from, and a link to that source's section of the About the data page.
export function AboutTheseNumbers({
  source,
  aboutHref,
  children,
}: {
  source: DataSource
  aboutHref: string
  children: ReactNode
}) {
  return (
    <details className="mt-5 border-t border-border pt-3 text-sm">
      <summary className="cursor-pointer font-medium text-primary">About these numbers</summary>
      {children}
      <p className="mt-2">
        Source:{' '}
        <a href={source.href} className={linkClass}>
          {source.name}
        </a>
        .{' '}
        <Link href={aboutHref} className={linkClass}>
          More about this data
        </Link>
      </p>
    </details>
  )
}
