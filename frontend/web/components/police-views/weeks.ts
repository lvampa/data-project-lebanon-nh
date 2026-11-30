import type { WeekFlag } from '@/lib/police-views/findings'

// "Mar 26", the first day of a week. Weeks count from `since`, the first day published.
export function weekStart(since: string, week: number): string {
  const start = new Date(`${since}T00:00:00Z`).getTime()
  return new Date(start + week * 7 * 86_400_000).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  })
}

function weekDate(since: string, week: number): Date {
  const start = new Date(`${since}T00:00:00Z`).getTime()
  return new Date(start + week * 7 * 86_400_000)
}

const month = (date: Date, withYear: boolean) =>
  date.toLocaleDateString('en-US', {
    month: 'short',
    ...(withYear && { year: 'numeric' }),
    timeZone: 'UTC',
  })

// "Dec 2025 to Nov 2026" for the weeks `first` to `last`, shortened to "Jan to Nov 2026" within
// one year and "Nov 2026" within one month.
export function weekRangeLabel(since: string, first: number, last: number): string {
  const from = weekDate(since, first)
  const to = weekDate(since, last)
  if (from.getUTCFullYear() !== to.getUTCFullYear()) {
    return `${month(from, true)} to ${month(to, true)}`
  }
  if (from.getUTCMonth() === to.getUTCMonth()) return month(to, true)
  return `${month(from, false)} to ${month(to, true)}`
}

export function weekNote(flag: WeekFlag): string | null {
  if (flag === 'thin') return 'Some logs for this week are missing.'
  if (flag === 'partial') return 'This week so far.'
  return null
}
