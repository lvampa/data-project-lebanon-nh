import type { Metadata } from 'next'
import { PopulationScreen } from '@/components/population/population-screen'

export const metadata: Metadata = {
  title: 'Population - Lebanon Data Project',
  description:
    'How many people live in Lebanon each year since 2010, and how its growth compares with Grafton County, New Hampshire, Hanover and Claremont.',
}

export default function PopulationPage() {
  return <PopulationScreen />
}
