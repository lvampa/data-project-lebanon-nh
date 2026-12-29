'use client'
import { Suspense } from 'react'
import { Await, PageStatus } from '@/components/data-status'
import { BuildingSection } from '@/components/properties/building-section'
import { FairnessSection } from '@/components/properties/fairness-section'
import { LandUseSection } from '@/components/properties/land-use-section'
import { MedianTile } from '@/components/properties/median-tile'
import { OwnersSection } from '@/components/properties/owners-section'
import { PropertySearch } from '@/components/properties/property-search'
import { SalesSection } from '@/components/properties/sales-section'
import { Section } from '@/components/properties/section'
import { ASSESSOR } from '@/components/properties/sources'
import { TaxSection } from '@/components/properties/tax-section'
import { useDataFile } from '@/components/use-data-file'
import { DATA_FILES } from '@/lib/data'
import { propertiesSummarySchema, propertyIndexSchema } from '@project/ui/lib/schemas'

export function PropertiesView() {
  const index = useDataFile(DATA_FILES.propertiesIndex, { schema: propertyIndexSchema })
  const summary = useDataFile(DATA_FILES.propertiesSummary, { schema: propertiesSummarySchema })
  return (
    <div className="flex flex-col gap-12">
      <PageStatus states={[index, summary]} />
      <header>
        <p className="eyebrow">Properties</p>
        <h1 className="mt-1.5 text-display-2">Lebanon&apos;s Land and Buildings</h1>
        <p className="mt-2 max-w-prose text-muted-foreground">
          Find any parcel by address, and see citywide values, taxes, sales and owners.
        </p>
      </header>
      <Section
        id="find"
        title="Find a Property"
        source={ASSESSOR}
        aboutNote="Search matches the address only. Owner names are not searched."
      >
        <Await states={[index]} reserve="min-h-8" size={28}>
          {([rows]) => (
            <Suspense>
              <PropertySearch rows={rows} />
            </Suspense>
          )}
        </Await>
      </Section>
      <MedianTile summary={summary} />
      <TaxSection summary={summary} />
      <FairnessSection summary={summary} />
      <SalesSection summary={summary} />
      <OwnersSection summary={summary} />
      <LandUseSection summary={summary} />
      <BuildingSection />
    </div>
  )
}
