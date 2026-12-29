import type { Metadata } from 'next'
import { StaffView } from '@/components/government'

export const metadata: Metadata = {
  title: 'City Staff - Lebanon Data Project',
  description: "Staff listed on Lebanon's website, by department.",
}

export default function StaffPage() {
  return <StaffView />
}
