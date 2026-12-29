import type { Metadata } from 'next'
import { GovernmentIndex } from '@/components/government'

export const metadata: Metadata = {
  title: 'Government - Lebanon Data Project',
  description: "City boards, the budget, staff and elected officials, from the city's own records.",
}

export default function GovernmentPage() {
  return <GovernmentIndex />
}
