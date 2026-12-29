'use client'
import { GOVERNMENT_SECTIONS } from '@/lib/government/sections'
import { SectionCard } from './section-card'
import { useSectionFacts } from './use-section-facts'
import { PageHeader } from '@/components/page-header'

export function GovernmentIndex() {
  const facts = useSectionFacts()
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title="Government"
        eyebrow="Government"
        lede="City boards, the budget, staff and elected officials, from the city's own records."
      />
      <ul className="m-0 grid list-none gap-4 p-0 sm:grid-cols-2">
        {GOVERNMENT_SECTIONS.map((section) => (
          <li key={section.href}>
            <SectionCard section={section} fact={facts[section.href]} />
          </li>
        ))}
      </ul>
    </div>
  )
}
