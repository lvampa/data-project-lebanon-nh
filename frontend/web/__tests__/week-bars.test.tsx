import '@testing-library/jest-dom/vitest'
import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { WeekBars } from '@/components/police-views/week-bars'
import { weekRangeLabel } from '@/components/police-views/weeks'

const SINCE = '2025-12-01'

describe('weekRangeLabel', () => {
  it('names both months and years across a year boundary', () => {
    expect(weekRangeLabel(SINCE, 0, 51)).toBe('Dec 2025 to Nov 2026')
  })

  it('names the year once when the weeks stay in one year', () => {
    expect(weekRangeLabel(SINCE, 40, 51)).toBe('Sep to Nov 2026')
  })

  it('names one month alone when the weeks stay in it', () => {
    expect(weekRangeLabel(SINCE, 48, 51)).toBe('Nov 2026')
  })
})

describe('WeekBars', () => {
  function bars(first: number, count: number, noun = 'calls') {
    render(
      <WeekBars
        weeks={new Array(count).fill(1)}
        first={first}
        max={1}
        flags={new Array(count).fill(null)}
        since={SINCE}
        noun={noun}
      />,
    )
  }

  it('captions the bars with the noun and the weeks they cover', () => {
    bars(0, 52)
    expect(screen.getByText('Calls per week, Dec 2025 to Nov 2026')).toBeInTheDocument()
  })

  it('follows a narrower date range', () => {
    bars(40, 12, 'entries')
    expect(screen.getByText('Entries per week, Sep to Nov 2026')).toBeInTheDocument()
  })

  it('keeps a one-month range short', () => {
    bars(48, 4)
    expect(screen.getByText('Calls per week, Nov 2026')).toBeInTheDocument()
  })

  it('puts the same words in the label of the graph', () => {
    bars(48, 4)
    expect(screen.getByRole('img')).toHaveAccessibleName('Calls per week, Nov 2026')
  })
})
