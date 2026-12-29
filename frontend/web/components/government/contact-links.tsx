import { phoneHref } from '@/lib/government/staff'
import type { StaffMember } from '@/lib/types'

const linkClass = 'text-primary underline underline-offset-4 hover:no-underline'

// Email and phone as links. A person with neither reads "Not listed", never a dash.
export function ContactLinks({ person }: { person: StaffMember }) {
  if (!person.email && !person.phone)
    return <span className="text-muted-foreground">Not listed</span>
  return (
    <span className="flex flex-col gap-1">
      {person.email && (
        <a href={`mailto:${person.email}`} className={`${linkClass} break-all`}>
          {person.email}
        </a>
      )}
      {person.phone && (
        <a href={phoneHref(person.phone)} className={linkClass}>
          {person.phone}
        </a>
      )}
    </span>
  )
}
