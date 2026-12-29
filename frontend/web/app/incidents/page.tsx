'use client'
import { Suspense } from 'react'
import { DATA_FILES } from '@/lib/data'
import { Await, PageStatus } from '@/components/data-status'
import { useDataFile } from '@/components/use-data-file'
import { IncidentsFilters, IncidentsFiltersFallback } from '@/components/incidents-filters'
import { IncidentsTable } from '@/components/incidents-table'
import { incidentsSchema } from '@project/ui/lib/schemas'

export default function IncidentsPage() {
  const incidentsFile = useDataFile(DATA_FILES.incidents, { schema: incidentsSchema })

  return (
    <div>
      <PageStatus states={[incidentsFile]} />
      <h1 className="text-display-2 mb-4">Incidents</h1>
      <Suspense fallback={<IncidentsFiltersFallback />}>
        <IncidentsFilters />
      </Suspense>
      <Await states={[incidentsFile]} reserve="min-h-150">
        {([incidents]) => (
          <Suspense>
            <IncidentsTable incidents={incidents} />
          </Suspense>
        )}
      </Await>
    </div>
  )
}
