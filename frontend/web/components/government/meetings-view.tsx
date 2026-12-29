'use client'
import { useState } from 'react'
import { TriangleAlert } from 'lucide-react'
import { meetingsFileSchema } from '@project/ui/lib/schemas'
import { Await, Figure, PageStatus } from '@/components/data-status'
import { useDataFile } from '@/components/use-data-file'
import { DATA_FILES } from '@/lib/data'
import { easternToday, longDate } from '@/lib/government/dates'
import { GOVINITY_URL, isStale, type MeetingsFile } from '@/lib/government/meetings'
import { BoardCard } from './board-card'
import { PageHeader } from './page-header'
import { SourceNote } from '@/components/source-note'
import { UpcomingList } from './upcoming-list'

export function MeetingsView() {
  const file = useDataFile(DATA_FILES.meetings, { schema: meetingsFileSchema })
  // Read once, so the page keeps one idea of today while it is open.
  const [now] = useState(() => new Date())
  const today = easternToday(now)
  const data = file.status === 'ready' ? file.data : null
  const nothing = data !== null && data.boards.length === 0 && data.meetings.length === 0

  return (
    <div className="flex flex-col gap-10">
      <PageStatus states={[file]} />
      <PageHeader
        title="Board Meetings"
        lede="The city's boards and commissions, with a link to each meeting on Govinity."
      />
      {nothing ? (
        <p>No board meetings are published yet.</p>
      ) : (
        <>
          <section aria-labelledby="next-heading" className="flex flex-col gap-4">
            <div>
              <h2 id="next-heading" className="text-display-3">
                Next 14 Days
              </h2>
              {file.status !== 'error' && (
                <p className="mt-1 text-sm text-muted-foreground">
                  Updated{' '}
                  <Figure
                    value={data && longDate(easternToday(new Date(data.generated_at)))}
                    className="min-w-32"
                  />
                </p>
              )}
            </div>
            <Await states={[file]} reserve="min-h-96">
              {([meetings]) => (
                <>
                  {isStale(meetings.generated_at, now) && <StaleNotice />}
                  <UpcomingList
                    meetings={meetings.meetings}
                    boards={meetings.boards}
                    today={today}
                  />
                </>
              )}
            </Await>
          </section>
          <section aria-labelledby="boards-heading" className="flex flex-col gap-4">
            <h2 id="boards-heading" className="text-display-3">
              How Often Each Board Meets
            </h2>
            <Await states={[file]} reserve="min-h-96">
              {([meetings]) => <Boards data={meetings} today={today} />}
            </Await>
          </section>
        </>
      )}
      <SourceNote
        source={{ name: 'City of Lebanon meetings on Govinity', href: GOVINITY_URL }}
        method="Counts are meetings held, not cancelled ones. This year's count is partial."
      />
    </div>
  )
}

function Boards({ data, today }: { data: MeetingsFile; today: string }) {
  const boards = [...data.boards].sort((a, b) => a.name.localeCompare(b.name))
  return (
    <ul className="m-0 grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-3">
      {boards.map((board) => (
        <li key={board.slug}>
          <BoardCard board={board} today={today} />
        </li>
      ))}
    </ul>
  )
}

function StaleNotice() {
  return (
    <p role="status" className="flex items-start gap-2 rounded-md border border-border p-3 text-sm">
      <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>
        Meetings may have changed since this update. Check{' '}
        <a
          href={GOVINITY_URL}
          className="font-medium text-primary underline underline-offset-4 hover:no-underline"
        >
          Govinity
        </a>
        .
      </span>
    </p>
  )
}
