import type { Metadata } from 'next'
import { PopulationView } from '@/components/population/population-view'
import { getElectionsData } from '@/lib/elections'

export const metadata: Metadata = {
  title: "Lebanon's population - Lebanon Data Project",
  description:
    'How many people live in Lebanon each year since 2010, and how its growth compares with Grafton County, New Hampshire, Hanover and Claremont.',
}

// The export writes the population series into the elections file.
export default function PopulationPage() {
  return <PopulationView population={getElectionsData().population} />
}
