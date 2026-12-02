import '@testing-library/jest-dom/vitest'
import { describe, expect, it } from 'vitest'
import { render } from '@testing-library/react'
import { ReportCard } from '@/components/police-map/report-card'
import type { FilteredCard } from '@/components/police-map/filtered-section'
import type { DataState } from '@/components/use-data-file'
import type { Address, PlaceCard } from '@/lib/types'
import { address } from './police-views-fixture'

const CARD: PlaceCard = {
  name: 'Ford',
  kind: 'place',
  lat: 43.64,
  lng: -72.25,
  count: 7,
  // 2 incidents and 2 alarms count. The traffic, the check and the paperwork do not.
  categories: { premises: 2, traffic: 1, alarms: 2, checks: 1, admin: 1 },
  types: [],
  outcomes: [],
  calls: [],
}

const READY: DataState<PlaceCard> = { status: 'ready', data: CARD, reload: () => {} }

function card(
  place: Address,
  state: DataState<PlaceCard>,
  filtered: FilteredCard | null = null,
  counts: number[] = [],
) {
  render(
    <ReportCard
      address={place}
      streetLabel={null}
      onStreet={[]}
      onChoose={() => {}}
      state={state}
      counts={counts}
      year="2026"
      since="2026-01-01"
      onClose={() => {}}
      filtered={filtered}
    />,
  )
}

const FORD = address('ford', { count: 7, place_total: 4 })

// The big number and what it counts, the first line under the name, as one string.
function headline(): string | null {
  const row = document.querySelector('b.text-display-2')?.parentElement
  return row ? [...row.children].map((part) => part.textContent).join(' ') : null
}

describe('a place card headline', () => {
  it('leads with the incidents and alarms there, not every entry that names the place', () => {
    card(FORD, READY)

    expect(headline()).toBe('4 incidents and alarms here')
  })

  it('shows the number before the details load, since the export gives it', () => {
    card(FORD, { status: 'loading' })

    expect(headline()).toBe('4 incidents and alarms here')
  })

  it('keeps every entry for a place with no total, such as the station', () => {
    card(address('station', { count: 90, place_total: null }), READY)

    expect(headline()).toBe('90 log entries here')
  })

  it('keeps every entry on a street', () => {
    card(address('main-st', { kind: 'road', count: 12 }), READY)

    expect(headline()).toBe('12 log entries on this street')
  })
})

describe('the rank line', () => {
  const COUNTS = [900, 400, 120, 50]

  it('is left off a place, whose headline is not the entry count it would rank', () => {
    card(FORD, READY, null, COUNTS)

    expect(document.body).not.toHaveTextContent(/busiest|Quieter than/)
  })

  it('stays on a street, which ranks the entries its headline counts', () => {
    card(address('main-st', { kind: 'road', count: 400 }), READY, null, COUNTS)

    expect(document.body).toHaveTextContent('2nd busiest of 4 streets in Lebanon')
  })
})
