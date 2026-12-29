import type { Metadata } from 'next'
import { Suspense } from 'react'
import { ParcelLoading, ParcelView } from '@/components/properties/parcel-view'

// One page for every parcel, so it is not worth a search result.
export const metadata: Metadata = {
  title: 'Property - Lebanon Data Project',
  robots: { index: false },
}

export default function ParcelRoute() {
  return (
    <Suspense fallback={<ParcelLoading states={[]} />}>
      <ParcelView />
    </Suspense>
  )
}
