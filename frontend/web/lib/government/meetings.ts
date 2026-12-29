import type * as z from 'zod/mini'
import type { boardSummarySchema, meetingSchema, meetingsFileSchema } from '@project/ui/lib/schemas'
import { addDays, dateOf, daysBetween, easternToday } from './dates'

export type Meeting = z.infer<typeof meetingSchema>
export type BoardSummary = z.infer<typeof boardSummarySchema>
export type MeetingsFile = z.infer<typeof meetingsFileSchema>

export const WINDOW_DAYS = 14
export const STALE_AFTER_DAYS = 7

export const GOVINITY_URL = 'https://public.govinity.com/portal/lebanonnh'

export interface MeetingDay {
  date: string
  meetings: Meeting[]
}

const byStart = (a: Meeting, b: Meeting): number =>
  (a.starts_at ?? '').localeCompare(b.starts_at ?? '')

// The meetings from today through the next 13 days, grouped by their Eastern day. A meeting
// with no start time has no day, so it is left out.
export function upcomingByDay(meetings: Meeting[], today: string): MeetingDay[] {
  const last = addDays(today, WINDOW_DAYS - 1)
  const inWindow = meetings
    .filter((m) => m.starts_at !== null)
    .filter((m) => dateOf(m.starts_at as string) >= today && dateOf(m.starts_at as string) <= last)
    .sort(byStart)

  const days: MeetingDay[] = []
  for (const meeting of inWindow) {
    const date = dateOf(meeting.starts_at as string)
    const day = days.at(-1)
    if (day?.date === date) day.meetings.push(meeting)
    else days.push({ date, meetings: [meeting] })
  }
  return days
}

// The first meeting after the window, for the page that has nothing inside it.
export function nextAfterWindow(meetings: Meeting[], today: string): Meeting | null {
  const first = addDays(today, WINDOW_DAYS)
  const later = meetings
    .filter((m) => m.starts_at !== null && dateOf(m.starts_at) >= first)
    .sort(byStart)
  return later[0] ?? null
}

export const windowEnd = (today: string): string => addDays(today, WINDOW_DAYS - 1)

export const isCancelled = (meeting: Meeting): boolean =>
  meeting.status?.trim().toLowerCase() === 'cancelled'

export function boardNames(meeting: Meeting, boards: BoardSummary[]): string[] {
  return meeting.boards.map((slug) => boards.find((b) => b.slug === slug)?.name ?? slug)
}

// The title when the person check has cleared one, or the board name in its place.
export function meetingHeading(meeting: Meeting, names: string[]): string {
  return meeting.title ?? names.join(' and ')
}

export function isStale(generatedAt: string, now: Date): boolean {
  const written = easternToday(new Date(generatedAt))
  return daysBetween(written, easternToday(now)) > STALE_AFTER_DAYS
}

export interface BoardCounts {
  lastFullYear: number
  heldLastFullYear: number
  thisYear: number
  heldThisYear: number
  lastHeld: string | null
}

export function boardCounts(board: BoardSummary, today: string): BoardCounts {
  const thisYear = Number(today.slice(0, 4))
  return {
    lastFullYear: thisYear - 1,
    heldLastFullYear: board.held_by_year[String(thisYear - 1)] ?? 0,
    thisYear,
    heldThisYear: board.held_by_year[String(thisYear)] ?? 0,
    lastHeld: board.last_held,
  }
}

export const DOCUMENT_LABELS = {
  agenda: 'Agenda',
  minutes: 'Minutes',
  recording: 'Recording',
  transcript: 'Transcript',
} as const
