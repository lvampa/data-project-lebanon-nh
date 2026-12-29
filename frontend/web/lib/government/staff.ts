import type { StaffMember } from '@/lib/types'

export const CITY_DIRECTORY_URL = 'https://www.lebanonnh.gov'

// The directories the staff export covers. The page says so, so a missing department reads as
// "not added yet" and not as "has no staff".
export const COVERED_DEPARTMENTS = 'Police, Fire, City Clerk and Airport'

export interface DepartmentSummary {
  name: string
  people: number
  sourceUrl: string
}

// One entry for each department, in name order. A department's link is its first row's source.
export function summarizeDepartments(staff: StaffMember[]): DepartmentSummary[] {
  const byName = new Map<string, DepartmentSummary>()
  for (const person of staff) {
    const found = byName.get(person.department)
    if (found) found.people += 1
    else {
      byName.set(person.department, {
        name: person.department,
        people: 1,
        sourceUrl: person.source_url,
      })
    }
  }
  return [...byName.values()].sort((a, b) => a.name.localeCompare(b.name))
}

// Staff whose name or title has every word typed, in the department picked. `department` is
// null for all of them.
export function filterStaff(
  staff: StaffMember[],
  query: string,
  department: string | null,
): StaffMember[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  return staff
    .filter((person) => department === null || person.department === department)
    .filter((person) => {
      const text = `${person.name} ${person.title ?? ''}`.toLowerCase()
      return words.every((word) => text.includes(word))
    })
}

export const phoneHref = (phone: string): string => `tel:${phone.replace(/[^\d+]/g, '')}`

export const peopleListed = (count: number): string =>
  `${count} ${count === 1 ? 'person' : 'people'} listed`
