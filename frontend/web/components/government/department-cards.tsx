import { ExternalLink } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@project/ui/components/ui/card'
import { peopleListed, type DepartmentSummary } from '@/lib/government/staff'

// One card for each department, linking to its page on the city's site.
export function DepartmentCards({ departments }: { departments: DepartmentSummary[] }) {
  return (
    <ul className="m-0 grid list-none grid-cols-2 gap-3 p-0 lg:grid-cols-4">
      {departments.map((department) => (
        <li key={department.name}>
          <Card className="h-full shadow-md">
            <CardHeader>
              <CardTitle>{department.name}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-1 text-sm">
              <p>{peopleListed(department.people)}</p>
              <a
                href={department.sourceUrl}
                className="inline-flex min-h-11 items-center gap-1.5 font-medium text-primary underline underline-offset-4 hover:no-underline"
              >
                City page
                <ExternalLink aria-hidden className="size-4" />
                <span className="sr-only">for {department.name}</span>
              </a>
            </CardContent>
          </Card>
        </li>
      ))}
    </ul>
  )
}
