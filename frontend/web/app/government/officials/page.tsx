import type { Metadata } from 'next'
import { OfficialsScreen } from '@/components/elections/officials-screen'

export const metadata: Metadata = {
  title: 'Elected Officials - Lebanon Data Project',
  description:
    'The seats on the city council, school board and library board, who holds each, and when the term ends.',
}

export default function OfficialsPage() {
  return <OfficialsScreen />
}
