// Dates in Lebanon's time. A meeting's `starts_at` has no offset and is America/New_York wall
// time, so it is read as text and never turned into a Date, which would shift it to the
// browser's zone. A plain date is "YYYY-MM-DD".
const DAY_MS = 24 * 60 * 60 * 1000
export const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
]
export const SHORT_MONTHS = MONTHS.map((month) => month.slice(0, 3))
export const WEEKDAYS = [
  'Sunday',
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
]

const eastern = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/New_York',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

// Today's date in Lebanon, whatever the browser's zone.
export function easternToday(now: Date): string {
  return eastern.format(now)
}

const parseDate = (date: string): Date => new Date(`${date}T00:00:00Z`)

export function addDays(date: string, days: number): string {
  return new Date(parseDate(date).getTime() + days * DAY_MS).toISOString().slice(0, 10)
}

export const dateOf = (stamp: string): string => stamp.slice(0, 10)

// "Dec" from "2026-12-28"
export const shortMonth = (date: string): string => SHORT_MONTHS[Number(date.slice(5, 7)) - 1]

// "December 28"
export function monthDay(date: string): string {
  const day = parseDate(date)
  return `${MONTHS[day.getUTCMonth()]} ${day.getUTCDate()}`
}

// "Monday, December 28"
export const dayHeading = (date: string): string =>
  `${WEEKDAYS[parseDate(date).getUTCDay()]}, ${monthDay(date)}`

// "6:30 PM" from "2026-12-28T18:30:00"
export function clockTime(stamp: string): string {
  const [hour, minute] = stamp.slice(11, 16).split(':').map(Number)
  return `${hour % 12 || 12}:${String(minute).padStart(2, '0')} ${hour < 12 ? 'AM' : 'PM'}`
}

// Whole days from `from` to `to`, both dates.
export const daysBetween = (from: string, to: string): number =>
  Math.round((parseDate(to).getTime() - parseDate(from).getTime()) / DAY_MS)
