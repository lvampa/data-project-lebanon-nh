import type { Metadata } from 'next'
import { Suspense } from 'react'
import { PropertiesView } from '@/components/properties/properties-view'

export const metadata: Metadata = {
  title: 'Properties - Lebanon Data Project',
  description:
    'Every parcel in Lebanon: what it is, who owns it, what it is assessed at, and what the tax rate means for a bill.',
}

export default function PropertiesPage() {
  return (
    <Suspense>
      <PropertiesView />
    </Suspense>
  )
}
