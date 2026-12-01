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

function heights(weeks: number[], max: number): (string | undefined)[] {
  const { container } = render(
    <WeekBars
      weeks={weeks}
      first={0}
      max={max}
      flags={new Array(weeks.length).fill(null)}
      since={SINCE}
      noun="calls"
    />,
  )
  return [...container.querySelectorAll<HTMLElement>('[data-tip-title]')].map(
    (bar) => bar.style.height,
  )
}

describe('WeekBars scale', () => {
  it('draws a quiet card on half the shared max, so its bars are twice as tall', () => {
    // 3 entries over 6 weeks is under one a week.
    expect(heights([0, 1, 0, 2, 0, 0], 8)).toEqual(['0%', '25%', '0%', '50%', '0%', '0%'])
  })

  it('caps a bar of a quiet card at the full height', () => {
    // 2 entries over 3 weeks is quiet, so the scale is 1 and a bar of 2 would pass the top.
    expect(heights([2, 0, 0], 2)).toEqual(['100%', '0%', '0%'])
  })

  it('leaves a card that averages a week or more on the shared scale', () => {
    expect(heights([1, 1, 2, 4], 8)).toEqual(['12.5%', '12.5%', '25%', '50%'])
  })

  it('keeps a week with one entry visible, and a week with none empty', () => {
    const { container } = render(
      <WeekBars
        weeks={[0, 1, 400]}
        first={0}
        max={400}
        flags={[null, null, null]}
        since={SINCE}
        noun="calls"
      />,
    )
    const [none, one, many] = [...container.querySelectorAll<HTMLElement>('[data-tip-title]')]
    expect(none.style.minHeight).toBe('')
    expect(one.style.minHeight).toBe('2px')
    expect(many.style.minHeight).toBe('2px')
    expect(one).toHaveAttribute('data-tip', '1 call')
    expect(many).toHaveAttribute('data-tip', '400 calls')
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
