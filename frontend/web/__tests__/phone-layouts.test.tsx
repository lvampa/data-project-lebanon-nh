import '@testing-library/jest-dom/vitest'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cloneElement, type ReactElement } from 'react'
import { render, screen, within } from '@testing-library/react'
import { ELECTIONS_DATA } from '../scripts/sample/elections-data'
import { OFFICIALS_STUB } from '../scripts/sample/officials-stub'
import { OfficialsView } from '@/components/elections/officials-view'
import { TurnoutChart } from '@/components/elections/turnout-chart'
import { isCounted } from '@/lib/elections/turnout'

// Recharts measures its container, and jsdom has no layout. This stand-in gives the chart a size.
vi.mock('recharts', async (importOriginal) => ({
  ...(await importOriginal<typeof import('recharts')>()),
  ResponsiveContainer: ({
    children,
  }: {
    children: ReactElement<{ width?: number; height?: number }>
  }) => cloneElement(children, { width: 320, height: 300 }),
}))

function onAPhone() {
  vi.stubGlobal('matchMedia', () => ({
    matches: true,
    addEventListener: () => {},
    removeEventListener: () => {},
  }))
}

afterEach(() => vi.unstubAllGlobals())

describe('on a phone', () => {
  it('puts the turnout legend under the chart', () => {
    onAPhone()
    render(<TurnoutChart elections={ELECTIONS_DATA.elections.filter(isCounted)} />)
    expect(screen.getByRole('list', { name: 'Legend' })).toBeInTheDocument()
  })

  it('has a card for each official as well as the table', () => {
    render(<OfficialsView elections={ELECTIONS_DATA.elections} block={OFFICIALS_STUB} />)
    const cards = screen.getByRole('list', { name: 'City Council cards' })
    const seats = OFFICIALS_STUB.officials.filter((o) => o.body === 'City Council')
    expect(within(cards).getAllByRole('listitem')).toHaveLength(seats.length)
    expect(cards).toHaveTextContent('Councilor A')
  })
})
