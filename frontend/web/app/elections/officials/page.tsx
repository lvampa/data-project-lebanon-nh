import type { Metadata } from 'next'
import { OfficialsView } from '@/components/elections/officials-view'
import { getElectionsData, getOfficials } from '@/lib/elections'

export const metadata: Metadata = {
  title: 'Who represents Lebanon - Lebanon Data Project',
  description:
    'The seats on the city council, school board and library board, who holds each, and when the term ends.',
}

export default function OfficialsPage() {
  return <OfficialsView block={getOfficials()} elections={getElectionsData().elections} />
}
