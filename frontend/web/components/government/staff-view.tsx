'use client'
import { useState } from 'react'
import { staffSchema } from '@project/ui/lib/schemas'
import { Input } from '@project/ui/components/ui/input'
import { Tabs } from '@project/ui/components/ui/tabs'
import { Await, PageStatus } from '@/components/data-status'
import { useDataFile } from '@/components/use-data-file'
import { DATA_FILES } from '@/lib/data'
import {
  CITY_DIRECTORY_URL,
  COVERED_DEPARTMENTS,
  filterStaff,
  peopleListed,
  summarizeDepartments,
} from '@/lib/government/staff'
import type { StaffMember } from '@/lib/types'
import { DepartmentCards } from './department-cards'
import { PageHeader } from './page-header'
import { SourceNote } from '@/components/source-note'
import { StaffDirectory } from './staff-directory'

const ALL = 'all'
const linkClass = 'font-medium text-primary underline underline-offset-4 hover:no-underline'

export function StaffView() {
  const file = useDataFile(DATA_FILES.staff, { schema: staffSchema })
  const nobody = file.status === 'ready' && file.data.length === 0

  return (
    <div className="flex flex-col gap-8">
      <PageStatus states={[file]} />
      <PageHeader
        title="City Staff"
        lede={
          nobody
            ? "Staff listed on the city's website, by department."
            : `Who to call or email, from the ${COVERED_DEPARTMENTS} directories. Other departments are not added yet.`
        }
      />
      {nobody ? (
        <p>
          The staff directory isn&apos;t published yet. The city&apos;s own directory is at{' '}
          <a href={CITY_DIRECTORY_URL} className={linkClass}>
            lebanonnh.gov
          </a>
          .
        </p>
      ) : (
        <>
          <section aria-labelledby="directory-heading" className="flex flex-col gap-4">
            <h2 id="directory-heading" className="sr-only">
              Directory
            </h2>
            <Await states={[file]} reserve="min-h-150">
              {([staff]) => <Directory staff={staff} />}
            </Await>
          </section>
          <section aria-labelledby="departments-heading" className="flex flex-col gap-4">
            <h2 id="departments-heading" className="text-display-3">
              Departments
            </h2>
            <Await states={[file]} reserve="min-h-48">
              {([staff]) => <DepartmentCards departments={summarizeDepartments(staff)} />}
            </Await>
          </section>
          <SourceNote
            source={{ name: "City of Lebanon's department directories", href: CITY_DIRECTORY_URL }}
            method="The count is people listed on the city's site, not employees."
          />
        </>
      )}
    </div>
  )
}

function Directory({ staff }: { staff: StaffMember[] }) {
  const [query, setQuery] = useState('')
  const [department, setDepartment] = useState(ALL)
  const departments = summarizeDepartments(staff)
  const found = filterStaff(staff, query, department === ALL ? null : department)

  return (
    <>
      <Input
        type="search"
        aria-label="Search by name or title"
        placeholder="Search by name or title"
        value={query}
        className="max-w-sm"
        onChange={(event) => setQuery(event.target.value)}
      />
      <div className="max-w-full overflow-x-auto">
        <Tabs
          variant="pill"
          value={department}
          onChange={setDepartment}
          items={[
            { id: ALL, label: 'All' },
            ...departments.map((d) => ({ id: d.name, label: d.name })),
          ]}
        />
      </div>
      <p role="status" className="text-sm text-muted-foreground">
        {peopleListed(found.length)}
      </p>
      {found.length === 0 ? <p>No staff match that search.</p> : <StaffDirectory staff={found} />}
    </>
  )
}
