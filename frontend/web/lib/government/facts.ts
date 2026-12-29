import type { StaffMember } from '@/lib/types'
import { basisOf, departmentsFor, totalFor, type BudgetsFile } from './budget'
import { clockTime, dayHeading, easternToday } from '@/lib/dates'
import {
  GOVINITY_URL,
  boardNames,
  isCancelled,
  isStale,
  upcomingByDay,
  type MeetingsFile,
} from './meetings'
import { CITY_DIRECTORY_URL, peopleListed, summarizeDepartments } from './staff'
import { dollars } from '@/lib/format'

export interface SectionFact {
  headline: string
  detail: string
  source: { name: string; href: string }
}

// The next meeting that is still on. A stale list gives none, since it may be wrong.
export function meetingFact(file: MeetingsFile, now: Date): SectionFact | null {
  if (isStale(file.generated_at, now)) return null
  const days = upcomingByDay(file.meetings, easternToday(now))
  const next = days.flatMap((day) => day.meetings).find((meeting) => !isCancelled(meeting))
  if (!next?.starts_at) return null
  return {
    headline: `${dayHeading(next.starts_at.slice(0, 10))}, ${clockTime(next.starts_at)}`,
    detail: `Next meeting: ${boardNames(next, file.boards).join(' and ')}`,
    source: { name: 'Govinity', href: GOVINITY_URL },
  }
}

// The first fund's spending in the latest year, which the budget page opens on.
export function budgetFact(file: BudgetsFile): SectionFact | null {
  const fund = file.funds[0]
  const year = file.years.at(-1)
  const book = file.sources[0]
  if (!fund || year === undefined || !book) return null
  const departments = departmentsFor(file, fund.code, 'spending')
  const total = totalFor(departments, year)
  if (total === null) return null
  return {
    headline: dollars(total),
    detail: `${fund.name} spending, ${year} ${basisOf(departments, year)}`,
    source: { name: book.label, href: book.url },
  }
}

export function staffFact(staff: StaffMember[]): SectionFact | null {
  if (staff.length === 0) return null
  const departments = summarizeDepartments(staff).length
  return {
    headline: peopleListed(staff.length),
    detail: `in ${departments} department ${departments === 1 ? 'directory' : 'directories'}`,
    source: { name: "City's directories", href: CITY_DIRECTORY_URL },
  }
}
