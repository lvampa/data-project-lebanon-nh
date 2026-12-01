import '@testing-library/jest-dom/vitest'
import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { PlacesView } from '@/components/police-views/places-view'
import { decodeActivity } from '@/lib/police-views/activity'
import { DEFAULT_FILTERS } from '@/lib/police-views/filters'
import { selectEntries } from '@/lib/police-views/select'
import { weeksInRange, weekFlags } from '@/lib/police-views/findings'
import { activityFile, address, times } from './police-views-fixture'

const ADDRESSES = [address('ford')]

function places(entries: ReturnType<typeof times>) {
  const activity = decodeActivity(activityFile(['ford'], entries), ADDRESSES)
  render(
    <PlacesView
      addresses={ADDRESSES}
      activity={activity}
      kept={selectEntries(activity, ADDRESSES, DEFAULT_FILTERS, 'place')}
      filters={DEFAULT_FILTERS}
      range={weeksInRange(weekFlags(activity), 0)}
      onShow={() => {}}
    />,
  )
}

describe('PlacesView', () => {
  it('is headed and captioned for incidents and alarms, not calls', () => {
    places(times(3, { pin: 'ford', day: 1, category: 'premises' }))

    expect(
      screen.getByRole('heading', { name: 'Places with the most incidents and alarms' }),
    ).toBeInTheDocument()
    expect(screen.getByText(/^Incidents and alarms per week, /)).toBeInTheDocument()
    expect(document.body).not.toHaveTextContent(/Calls per week/)
  })

  it('says incident or alarm for a week with one, and incidents and alarms for more', () => {
    places([
      { pin: 'ford', day: 1, category: 'alarms' },
      ...times(2, { pin: 'ford', day: 8, category: 'premises' }),
    ])

    const tips = [...document.querySelectorAll('[data-tip-title^="Week of"]')].map((bar) =>
      bar.getAttribute('data-tip'),
    )
    // The last week also carries a note that it is still filling in.
    expect(tips[0]).toBe('1 incident or alarm')
    expect(tips[1]).toMatch(/^2 incidents and alarms/)
  })

  it('asks for a wider range when nothing matches', () => {
    places([{ pin: 'ford', day: 1, category: 'traffic' }])

    expect(
      screen.getByText('No incidents or alarms match these filters. Try a wider date range.'),
    ).toBeInTheDocument()
  })
})
