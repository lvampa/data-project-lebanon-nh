'use client'
import { useSearchParams } from 'next/navigation'
import { DataStatus, PageStatus } from '@/components/data-status'
import { ParcelPage, ParcelTop } from '@/components/properties/parcel-page'
import { PropertySearch } from '@/components/properties/property-search'
import { useDataFile, type DataState } from '@/components/use-data-file'
import { DATA_FILES } from '@/lib/data'
import { parcelFile } from '@/lib/properties/format'
import {
  parcelDetailSchema,
  propertiesSummarySchema,
  propertyIndexSchema,
  zonesFileSchema,
} from '@project/ui/lib/schemas'
import type { PropertyIndexRow } from '@/lib/properties/types'

export function ParcelNotFound({
  rows,
  onRetry,
}: {
  rows: PropertyIndexRow[] | null
  onRetry?: () => void
}) {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-display-2">No parcel with that ID</h1>
      <p className="max-w-prose text-muted-foreground">Search for the address instead.</p>
      {rows && <PropertySearch rows={rows} />}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="w-fit text-sm font-medium text-primary underline underline-offset-4 hover:no-underline"
        >
          Try loading it again
        </button>
      )}
    </div>
  )
}

// The title is the address, so it waits with the page. The link back and the ID are where the
// loaded page has them.
export function ParcelLoading({ id, states }: { id?: string; states: DataState<unknown>[] }) {
  return (
    <div className="flex flex-col gap-8">
      <PageStatus states={states} />
      <header>
        <ParcelTop id={id} />
      </header>
      <DataStatus states={states} className="min-h-150" />
    </div>
  )
}

// The parcel in `?id=`, read from its own file. The site is a static export, so there is no
// route for each parcel.
export function ParcelView() {
  const id = useSearchParams().get('id')
  const parcel = useDataFile(id ? parcelFile(id) : null, {
    shared: false,
    schema: parcelDetailSchema,
  })
  const index = useDataFile(DATA_FILES.propertiesIndex, { schema: propertyIndexSchema })
  const summary = useDataFile(DATA_FILES.propertiesSummary, { schema: propertiesSummarySchema })
  const zones = useDataFile(
    parcel.status === 'ready' && parcel.data.zone ? DATA_FILES.propertiesZones : null,
    { schema: zonesFileSchema },
  )
  const rows = index.status === 'ready' ? index.data : null

  if (!id) return <ParcelNotFound rows={rows} />
  if (parcel.status === 'error') return <ParcelNotFound rows={rows} onRetry={parcel.retry} />
  if (parcel.status !== 'ready') return <ParcelLoading id={id} states={[parcel]} />
  return (
    <ParcelPage
      parcel={parcel.data}
      summary={summary.status === 'ready' ? summary.data : null}
      zones={zones.status === 'ready' ? zones.data : null}
    />
  )
}
