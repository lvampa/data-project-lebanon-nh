import { dateOf, dayHeading, monthDay } from '@/lib/government/dates'
import {
  GOVINITY_URL,
  boardNames,
  nextAfterWindow,
  upcomingByDay,
  windowEnd,
  type BoardSummary,
  type Meeting,
} from '@/lib/government/meetings'
import { MeetingRow } from './meeting-row'

// The next 14 days of meetings, a day at a time. With none, it says so and shows the next one.
export function UpcomingList({
  meetings,
  boards,
  today,
}: {
  meetings: Meeting[]
  boards: BoardSummary[]
  today: string
}) {
  const days = upcomingByDay(meetings, today)
  if (days.length === 0) return <NothingPosted meetings={meetings} boards={boards} today={today} />

  return (
    <div className="flex flex-col gap-4">
      {days.map((day) => (
        <section
          key={day.date}
          aria-labelledby={`day-${day.date}`}
          className="rounded-xl border border-border bg-card px-4.5 pt-3.5 shadow-md"
        >
          <h3 id={`day-${day.date}`} className="border-b border-border pb-2 text-lg font-semibold">
            {dayHeading(day.date)}
          </h3>
          <ul className="m-0 flex list-none flex-col divide-y divide-border p-0">
            {day.meetings.map((meeting) => (
              <MeetingRow
                key={meeting.id}
                meeting={meeting}
                boardNames={boardNames(meeting, boards)}
              />
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

function NothingPosted({
  meetings,
  boards,
  today,
}: {
  meetings: Meeting[]
  boards: BoardSummary[]
  today: string
}) {
  const next = nextAfterWindow(meetings, today)
  return (
    <div className="flex flex-col gap-3">
      <p>
        No meetings are posted for {monthDay(today)} to {monthDay(windowEnd(today))}.
      </p>
      {next?.starts_at && (
        <>
          <p>Next posted meeting, {dayHeading(dateOf(next.starts_at))}:</p>
          <ul className="m-0 list-none rounded-xl border border-border bg-card px-4.5 shadow-md">
            <MeetingRow meeting={next} boardNames={boardNames(next, boards)} />
          </ul>
        </>
      )}
      <p>
        <a
          href={GOVINITY_URL}
          className="font-medium text-primary underline underline-offset-4 hover:no-underline"
        >
          See every meeting on Govinity
        </a>
      </p>
    </div>
  )
}
