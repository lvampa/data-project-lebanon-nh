import '@testing-library/jest-dom/vitest'
import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { OfficersView } from '@/components/police-views/officers-view'
import { decodeActivity } from '@/lib/police-views/activity'
import { activityFile, address, times } from './police-views-fixture'

const ADDRESSES = [address('ford')]

function view(entries: ReturnType<typeof times>) {
  const activity = decodeActivity(activityFile(['ford'], entries), ADDRESSES)
  render(
    <OfficersView
      activity={activity}
      kept={new Uint8Array(activity.size).fill(1)}
      noun="log entries"
      rangeLabel="Jan 2026"
      coverage=""
      onShow={() => {}}
    />,
  )
}

describe('OfficersView', () => {
  it('gives an officer with one entry a card, below the busier officers', () => {
    view([
      ...times(30, { pin: 'ford', day: 1, officer: 'A. Busy' }),
      { pin: 'ford', day: 2, officer: 'B. Rare', source: null },
    ])

    const cards = screen.getAllByRole('article')
    expect(cards.map((card) => card.querySelector('h3')?.textContent)).toEqual([
      'A. Busy',
      'B. Rare',
    ])
    expect(cards[1]).toHaveTextContent(/\d+% self-initiated.*\d+% dispatched/)
    expect(cards[1]).not.toHaveTextContent('NaN')
    expect(screen.getByText(/2 officers with log entries in Jan 2026/)).toBeInTheDocument()
  })

  it('says 1 officer for a single officer, and mentions no minimum', () => {
    view([{ pin: 'ford', day: 1, officer: 'B. Rare' }])

    expect(screen.getByText(/1 officer with log entries in Jan 2026/)).toBeInTheDocument()
    expect(screen.queryByText(/or more|fewer than/)).toBeNull()
    expect(screen.getByRole('img', { name: 'Activity by hour of day' })).toBeInTheDocument()
  })
})
