import type { ReactNode } from 'react'
import { AboutTheseNumbers, type DataSource } from '@project/ui/components/site/about-these-numbers'
import { ABOUT_PROPERTIES } from '@/components/properties/sources'

// One section of the town page: a heading, the figures, and the fold-out that names the source.
export function Section({
  id,
  title,
  sub,
  source,
  aboutNote,
  children,
}: {
  id: string
  title: string
  sub?: string
  source: DataSource
  aboutNote: string
  children: ReactNode
}) {
  return (
    <section aria-labelledby={`${id}-heading`} className="flex flex-col gap-4">
      <div>
        <h2 id={`${id}-heading`} className="text-display-3">
          {title}
        </h2>
        {sub && <p className="mt-1 max-w-prose text-sm text-muted-foreground">{sub}</p>}
      </div>
      {children}
      <AboutTheseNumbers source={source} aboutHref={ABOUT_PROPERTIES}>
        <p className="mt-2">{aboutNote}</p>
      </AboutTheseNumbers>
    </section>
  )
}
