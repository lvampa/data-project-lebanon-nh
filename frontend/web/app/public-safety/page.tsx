'use client'
import { DATA_FILES } from '@/lib/data'
import { useDataFile } from '@/components/use-data-file'
import { PoliceViews } from '@/components/police-views/police-views'
import { addressesSchema, statsSchema } from '@project/ui/lib/schemas'

export default function PublicSafetyPage() {
  const addresses = useDataFile(DATA_FILES.addresses, { schema: addressesSchema })
  const stats = useDataFile(DATA_FILES.stats, { schema: statsSchema })
  return <PoliceViews addresses={addresses} stats={stats} />
}
