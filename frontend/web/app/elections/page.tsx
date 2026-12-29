import type { Metadata } from 'next'
import { ElectionsScreen } from '@/components/elections/elections-screen'

export const metadata: Metadata = {
  title: 'Elections - Lebanon Data Project',
  description: 'Turnout since 2015, and the results of each March city election.',
}

export default function ElectionsPage() {
  return <ElectionsScreen />
}
