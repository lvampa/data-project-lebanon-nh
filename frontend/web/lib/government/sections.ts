import { CalendarDays, Landmark, Users, Vote, type LucideIcon } from 'lucide-react'

export interface GovernmentSection {
  title: string
  description: string
  href: string
  icon: LucideIcon
}

// One card on the Government index for each page.
export const GOVERNMENT_SECTIONS: GovernmentSection[] = [
  {
    title: 'Board Meetings',
    description: 'When the boards meet next, and how often each one has met.',
    href: '/government/meetings',
    icon: CalendarDays,
  },
  {
    title: 'City Budget',
    description: "The city's budget by department, from its budget books.",
    href: '/government/budget',
    icon: Landmark,
  },
  {
    title: 'City Staff',
    description: "Staff listed on the city's website, by department.",
    href: '/government/staff',
    icon: Users,
  },
  {
    title: 'Elected Officials',
    description: 'Who holds each council, school board and library seat, and until when.',
    href: '/government/officials',
    icon: Vote,
  },
]
