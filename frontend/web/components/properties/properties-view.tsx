'use client'
import { DataStatus } from '@/components/data-status'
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
  if (index.status !== 'ready' || summary.status !== 'ready') {
    return <DataStatus states={[index, summary]} />
  }
  const figures = summary.data
  return (
    <div className="flex flex-col gap-12">
      <header>
        <p className="eyebrow">Properties</p>
        <h1 className="mt-1.5 text-display-2">Lebanon&apos;s land and buildings</h1>
        <p className="mt-2 max-w-prose text-muted-foreground">
          Every parcel in the city: what it is, who owns it, and what it is assessed at.
        </p>
      </header>
      <Section
        id="find"
        title="Find a property"
        source={ASSESSOR}
        aboutNote="Search matches the address only. Owner names are not searched."
      >
        <PropertySearch rows={index.data} />
      </Section>
      <MedianTile summary={figures} />
      <TaxSection summary={figures} />
      <FairnessSection summary={figures} />
      <SalesSection summary={figures} />
      <OwnersSection summary={figures} />
      <LandUseSection summary={figures} />
      <BuildingSection />
    </div>
  )
}
