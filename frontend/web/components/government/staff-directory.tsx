import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import type { StaffMember } from '@/lib/types'
import { ContactLinks } from './contact-links'

// The directory as a table from the `sm` width up, and as one card for each person below it.
export function StaffDirectory({ staff }: { staff: StaffMember[] }) {
  return (
    <>
      <div className="hidden sm:block">
        <Table aria-label="Staff directory">
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Title</TableHead>
              <TableHead>Department</TableHead>
              <TableHead>Division</TableHead>
              <TableHead>Contact</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {staff.map((person) => (
              <TableRow key={person.id}>
                <TableCell className="font-medium">{person.name}</TableCell>
                <TableCell>{person.title}</TableCell>
                <TableCell>{person.department}</TableCell>
                <TableCell>{person.division}</TableCell>
                <TableCell>
                  <ContactLinks person={person} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul aria-label="Staff cards" className="m-0 flex list-none flex-col gap-3 p-0 sm:hidden">
        {staff.map((person) => (
          <li
            key={person.id}
            className="flex flex-col gap-1 rounded-xl border border-border bg-card p-4 shadow-md"
          >
            <p className="font-medium">{person.name}</p>
            {person.title && <p className="text-sm">{person.title}</p>}
            <p className="text-sm text-muted-foreground">
              {[person.department, person.division].filter(Boolean).join(', ')}
            </p>
            <p className="mt-1 text-sm">
              <ContactLinks person={person} />
            </p>
          </li>
        ))}
      </ul>
    </>
  )
}
