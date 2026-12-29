'use client'
import { DataStatus, PageStatus } from '@/components/data-status'
import { useElections } from '@/components/elections/use-elections'
import { popFor } from '@/lib/population/population'
import { PopulationFrame, PopulationView } from './population-view'

// The export writes the population series into the elections file.
export function PopulationScreen() {
  const file = useElections()
  if (file.status === 'ready' && popFor(file.data.population, 'Lebanon').length > 0) {
    return <PopulationView population={file.data.population} />
  }
  return (
    <>
      <PageStatus states={[file]} />
      <PopulationFrame>
        {file.status === 'ready' ? (
          <p>No population estimates are published yet.</p>
        ) : (
          <DataStatus states={[file]} className="min-h-150" />
        )}
      </PopulationFrame>
    </>
  )
}
