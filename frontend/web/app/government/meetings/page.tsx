import type { Metadata } from 'next'
import { MeetingsView } from '@/components/government'

export const metadata: Metadata = {
  title: 'Board Meetings - Lebanon Data Project',
  description: "The city's boards and commissions, with a link to each meeting on Govinity.",
}

export default function MeetingsPage() {
  return <MeetingsView />
}
