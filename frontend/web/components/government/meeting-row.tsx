import { Ban, ExternalLink } from 'lucide-react'
import { Tag } from '@project/ui/components/ui/tag'
import { clockTime } from '@/lib/government/dates'
import {
  DOCUMENT_LABELS,
  isCancelled,
  meetingHeading,
  type Meeting,
} from '@/lib/government/meetings'

// One meeting. A cancelled one stays in the list, struck through, with an icon and the word.
export function MeetingRow({ meeting, boardNames }: { meeting: Meeting; boardNames: string[] }) {
  const cancelled = isCancelled(meeting)
  const heading = meetingHeading(meeting, boardNames)
  const showBoards = meeting.title !== null && boardNames.length > 0

  return (
    <li className="flex flex-col gap-2 py-4 sm:flex-row sm:items-start sm:gap-6">
      <p className="w-24 shrink-0 font-medium tabular-nums">
        {meeting.starts_at ? clockTime(meeting.starts_at) : ''}
      </p>
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div>
          <p className={cancelled ? 'font-medium line-through' : 'font-medium'}>{heading}</p>
          {showBoards && <p className="text-sm text-muted-foreground">{boardNames.join(', ')}</p>}
          <p className="text-sm text-muted-foreground">
            {meeting.location ?? 'Location on Govinity'}
          </p>
        </div>
        {cancelled && (
          <p className="inline-flex items-center gap-1.5 text-sm font-medium">
            <Ban aria-hidden className="size-4" />
            Cancelled
          </p>
        )}
        {meeting.has.length > 0 && (
          <ul className="flex list-none flex-wrap gap-1.5 p-0" aria-label="Posted">
            {meeting.has.map((kind) => (
              <li key={kind}>
                <Tag>{DOCUMENT_LABELS[kind]}</Tag>
              </li>
            ))}
          </ul>
        )}
      </div>
      <a
        href={meeting.url}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex min-h-11 w-full items-center justify-center gap-1.5 rounded-md border border-border px-3 text-sm font-medium text-primary hover:bg-accent sm:w-auto"
      >
        See on Govinity
        <ExternalLink aria-hidden className="size-4" />
        <span className="sr-only">(opens in a new tab)</span>
      </a>
    </li>
  )
}
