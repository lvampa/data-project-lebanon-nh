import type { WeekFlag } from '@/lib/police-views/findings'
import { addDays, shortMonth } from '@/lib/dates'

const weekDate = (since: string, week: number): string => addDays(since, week * 7)

// "Mar 26", the first day of a week. Weeks count from `since`, the first day published.
export function weekStart(since: string, week: number): string {
  const date = weekDate(since, week)
  return `${shortMonth(date)} ${Number(date.slice(8))}`
}

const month = (date: string, withYear: boolean) =>
  withYear ? `${shortMonth(date)} ${date.slice(0, 4)}` : shortMonth(date)

// "Dec 2025 to Nov 2026" for the weeks `first` to `last`, shortened to "Jan to Nov 2026" within
// one year and "Nov 2026" within one month.
export function weekRangeLabel(since: string, first: number, last: number): string {
  const from = weekDate(since, first)
  const to = weekDate(since, last)
  if (from.slice(0, 4) !== to.slice(0, 4)) {
    return `${month(from, true)} to ${month(to, true)}`
  }
  if (from.slice(0, 7) === to.slice(0, 7)) return month(to, true)
  return `${month(from, false)} to ${month(to, true)}`
}

export function weekNote(flag: WeekFlag): string | null {
  if (flag === 'thin') return 'Some logs for this week are missing.'
  if (flag === 'partial') return 'This week so far.'
  return null
}
