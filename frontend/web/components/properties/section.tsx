import type { ReactNode } from 'react'
import { AboutTheseNumbers, type DataSource } from '@project/ui/components/site/about-these-numbers'
import { ABOUT_PROPERTIES } from '@/components/properties/sources'
import { PageSection } from '@/components/page-section'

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
    <PageSection id={`${id}-heading`} title={title} sub={sub} prose>
      {children}
      <AboutTheseNumbers source={source} aboutHref={ABOUT_PROPERTIES}>
        <p className="mt-2">{aboutNote}</p>
      </AboutTheseNumbers>
    </PageSection>
  )
}
