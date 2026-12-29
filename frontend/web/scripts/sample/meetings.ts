// meetings.json for the sample mode, in the shape tools/report-gen/src/meetings.rs writes. The
// dates are built from today, so "the next 14 days" is never empty in dev. `quiet` pushes every
// upcoming meeting past that window, to show the empty state.
const DAY_MS = 24 * 60 * 60 * 1000
const PORTAL = 'https://public.govinity.com/portal/lebanonnh/meetings'

type Has = 'agenda' | 'minutes' | 'recording' | 'transcript'

interface MeetingEntry {
  id: number
  title: string | null
  starts_at: string | null
  boards: string[]
  location: string | null
  status: string | null
  url: string
  has: Has[]
}

interface BoardSummary {
  name: string
  slug: string
  held_by_year: Record<string, number>
  last_held: string | null
}

export interface MeetingsFile {
  generated_at: string
  boards: BoardSummary[]
  meetings: MeetingEntry[]
}

// The offset is left off, as the export leaves it: the time is Lebanon local time.
function localStamp(now: Date, daysFromNow: number, time: string): string {
  const day = new Date(now.getTime() + daysFromNow * DAY_MS).toISOString().slice(0, 10)
  return `${day}T${time}`
}

const dateOf = (stamp: string): string => stamp.slice(0, 10)

export function buildMeetings(
  now: Date,
  { quiet = false }: { quiet?: boolean } = {},
): MeetingsFile {
  const upcoming = (days: number): number => (quiet ? days + 30 : days)
  const year = String(now.getUTCFullYear())

  const meeting = (
    id: number,
    daysFromNow: number,
    time: string,
    rest: Omit<MeetingEntry, 'id' | 'starts_at' | 'url'>,
  ): MeetingEntry => ({
    id,
    starts_at: localStamp(now, daysFromNow, time),
    url: `${PORTAL}/sample-${id}`,
    ...rest,
  })

  const meetings: MeetingEntry[] = [
    meeting(1, upcoming(6), '18:30:00', {
      title: 'Regular Meeting',
      boards: ['planning-board'],
      location: 'Example Hall, Room 1',
      status: 'Scheduled',
      has: ['agenda'],
    }),
    meeting(2, upcoming(12), '19:00:00', {
      title: null,
      boards: ['city-council'],
      location: null,
      status: 'Scheduled',
      has: [],
    }),
    meeting(3, upcoming(3), '17:00:00', {
      title: 'Joint Work Session',
      boards: ['city-council', 'planning-board'],
      location: 'Example Hall',
      status: 'Cancelled',
      has: ['agenda'],
    }),
    meeting(4, -8, '18:30:00', {
      title: 'Regular Meeting',
      boards: ['planning-board'],
      location: 'Example Hall',
      status: 'Held',
      has: ['agenda', 'minutes', 'recording', 'transcript'],
    }),
    {
      id: 5,
      title: 'Regular Meeting',
      starts_at: null,
      boards: ['zoning-board-of-adjustment'],
      location: null,
      status: null,
      url: `${PORTAL}/sample-5`,
      has: [],
    },
    meeting(6, -6, '19:00:00', {
      title: null,
      boards: ['city-council'],
      location: null,
      status: 'Held',
      has: ['agenda', 'minutes'],
    }),
    meeting(7, -15, '18:00:00', {
      title: 'Hearing',
      boards: ['zoning-board-of-adjustment'],
      location: 'Example Hall',
      status: 'Held',
      has: ['agenda', 'recording'],
    }),
    meeting(8, -200, '17:30:00', {
      title: 'Site Walk',
      boards: ['conservation-commission'],
      location: null,
      status: 'Held',
      has: [],
    }),
  ]

  const lastHeld = (slug: string): string | null => {
    const held = meetings
      .filter((m) => m.status === 'Held' && m.starts_at && m.boards.includes(slug))
      .map((m) => dateOf(m.starts_at as string))
      .sort()
    return held.at(-1) ?? null
  }
  const conservationYear = String(new Date(now.getTime() - 200 * DAY_MS).getUTCFullYear())

  const boards: BoardSummary[] = [
    {
      name: 'Planning Board',
      slug: 'planning-board',
      held_by_year: {
        [String(now.getUTCFullYear() - 2)]: 21,
        [String(now.getUTCFullYear() - 1)]: 22,
        [year]: 20,
      },
      last_held: lastHeld('planning-board'),
    },
    {
      name: 'City Council',
      slug: 'city-council',
      held_by_year: {
        [String(now.getUTCFullYear() - 2)]: 24,
        [String(now.getUTCFullYear() - 1)]: 25,
        [year]: 23,
      },
      last_held: lastHeld('city-council'),
    },
    {
      name: 'Zoning Board of Adjustment',
      slug: 'zoning-board-of-adjustment',
      held_by_year: { [String(now.getUTCFullYear() - 1)]: 11, [year]: 10 },
      last_held: lastHeld('zoning-board-of-adjustment'),
    },
    {
      name: 'Conservation Commission',
      slug: 'conservation-commission',
      held_by_year: { [conservationYear]: 3 },
      last_held: lastHeld('conservation-commission'),
    },
  ]

  return { generated_at: now.toISOString().replace(/\.\d+Z$/, '+00:00'), boards, meetings }
}
