import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { clearDataFileCache } from '@/components/use-data-file'
import { MeetingsView } from '@/components/government'
import { addDays, clockTime, dayHeading, easternToday, longDate } from '@/lib/government/dates'
import { buildMeetings } from '../scripts/sample/meetings'

// 2026-12-22, 6 a.m. in Lebanon.
const NOW = new Date('2026-12-22T11:00:00Z')

function serve(body: unknown, ok = true) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({ ok, status: ok ? 200 : 500, json: async () => body })),
  )
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(NOW)
  clearDataFileCache()
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('dates in Lebanon time', () => {
  it('reads a stamp as written, whatever the zone', () => {
    expect(clockTime('2026-12-28T18:30:00')).toBe('6:30 PM')
    expect(clockTime('2026-12-28T00:05:00')).toBe('12:05 AM')
    expect(clockTime('2026-12-28T12:00:00')).toBe('12:00 PM')
    expect(dayHeading('2026-12-28')).toBe('Monday, December 28')
    expect(longDate('2026-12-14')).toBe('December 14, 2026')
    expect(addDays('2026-12-22', 13)).toBe('2027-01-04')
  })

  it('finds today in Eastern time, not UTC', () => {
    expect(easternToday(new Date('2026-12-23T03:30:00Z'))).toBe('2026-12-22')
  })
})

describe('the meetings page', () => {
  it('lists each meeting under its day, linked to Govinity', async () => {
    serve(buildMeetings(NOW))
    render(<MeetingsView />)
    const day = await screen.findByRole('heading', { name: 'Monday, December 28' })
    const section = day.closest('section') as HTMLElement
    expect(within(section).getByText('6:30 PM')).toBeInTheDocument()
    const link = within(section).getByRole('link', { name: /See on Govinity/ })
    expect(link).toHaveAttribute(
      'href',
      'https://public.govinity.com/portal/lebanonnh/meetings/sample-1',
    )
  })

  it('shows the board name when a title is null, and never the word null', async () => {
    serve(buildMeetings(NOW))
    const { container } = render(<MeetingsView />)
    const day = await screen.findByRole('heading', { name: 'Sunday, January 3' })
    const section = day.closest('section') as HTMLElement
    expect(within(section).getByText('City Council')).toBeInTheDocument()
    expect(within(section).getByText('Location on Govinity')).toBeInTheDocument()
    expect(container.textContent).not.toMatch(/null/i)
  })

  it('marks a cancelled meeting with the word', async () => {
    serve(buildMeetings(NOW))
    render(<MeetingsView />)
    await screen.findByText('Joint Work Session')
    expect(screen.getByText('Cancelled')).toBeInTheDocument()
  })

  it('leaves out a meeting with no start time', async () => {
    serve(buildMeetings(NOW))
    render(<MeetingsView />)
    await screen.findByText('Joint Work Session')
    expect(screen.queryByText(/sample-5/)).not.toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /See on Govinity/ })).toHaveLength(3)
  })

  it('says so when nothing is posted, and shows the next meeting', async () => {
    serve(buildMeetings(NOW, { quiet: true }))
    render(<MeetingsView />)
    expect(
      await screen.findByText('No meetings are posted for December 22 to January 4.'),
    ).toBeInTheDocument()
    expect(screen.getByText(/Next posted meeting/)).toBeInTheDocument()
  })

  it('warns when the list is more than 7 days old', async () => {
    const file = buildMeetings(NOW)
    serve({ ...file, generated_at: '2026-12-10T11:00:00+00:00' })
    render(<MeetingsView />)
    expect(
      await screen.findByText(/Meetings may have changed since this update/),
    ).toBeInTheDocument()
    expect(screen.getByText('Updated December 10, 2026')).toBeInTheDocument()
  })

  it('does not warn about a fresh list', async () => {
    serve(buildMeetings(NOW))
    render(<MeetingsView />)
    await screen.findByText('Joint Work Session')
    expect(screen.queryByText(/Meetings may have changed/)).not.toBeInTheDocument()
  })

  it('shows each board with last year, this year and the last meeting', async () => {
    serve(buildMeetings(NOW))
    render(<MeetingsView />)
    const title = await screen.findByText('Planning Board', {
      selector: '[data-slot="card-title"]',
    })
    const card = title.closest('[data-slot="card"]') as HTMLElement
    expect(within(card).getByText('22 in 2025')).toBeInTheDocument()
    expect(within(card).getByText('20 so far in 2026')).toBeInTheDocument()
    expect(within(card).getByText('Last met December 14, 2026')).toBeInTheDocument()
  })

  it('says a board held no meetings last year', async () => {
    serve(buildMeetings(NOW))
    render(<MeetingsView />)
    const title = await screen.findByText('Conservation Commission', {
      selector: '[data-slot="card-title"]',
    })
    const card = title.closest('[data-slot="card"]') as HTMLElement
    expect(within(card).getByText('No meetings held in 2025')).toBeInTheDocument()
  })

  it('says none are published for an empty file', async () => {
    serve({ ...buildMeetings(NOW), boards: [], meetings: [] })
    render(<MeetingsView />)
    expect(await screen.findByText('No board meetings are published yet.')).toBeInTheDocument()
  })

  it('shows the error panel when the fetch fails', async () => {
    serve({}, false)
    render(<MeetingsView />)
    expect(await screen.findAllByRole('button', { name: 'Try again' })).toHaveLength(2)
    expect(screen.getAllByRole('alert')).toHaveLength(1)
  })

  it('shows the error panel when the file fails its schema', async () => {
    serve({ sample: 'does not match' })
    render(<MeetingsView />)
    expect(await screen.findAllByRole('button', { name: 'Try again' })).toHaveLength(2)
  })
})
