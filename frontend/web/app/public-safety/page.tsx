'use client'
import { DATA_FILES } from '@/lib/data'
import { DataStatus } from '@/components/data-status'
import { useDataFile } from '@/components/use-data-file'
import { PoliceViews } from '@/components/police-views/police-views'
import { addressesSchema, statsSchema } from '@project/ui/lib/schemas'

export default function PublicSafetyPage() {
  const addresses = useDataFile(DATA_FILES.addresses, { schema: addressesSchema })
  const stats = useDataFile(DATA_FILES.stats, { schema: statsSchema })
  if (addresses.status !== 'ready' || stats.status !== 'ready') {
    return <DataStatus states={[addresses, stats]} />
  }
  return <PoliceViews addresses={addresses.data} stats={stats.data} />
}
