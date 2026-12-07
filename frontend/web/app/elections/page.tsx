import type { Metadata } from 'next'
import { ElectionsView } from '@/components/elections/elections-view'
import { getElectionsData } from '@/lib/elections'

export const metadata: Metadata = {
  title: 'Elections - Lebanon Data Project',
  description: 'Turnout by ward for every Lebanon election since 2015.',
}

export default function ElectionsPage() {
  return <ElectionsView data={getElectionsData()} />
}
