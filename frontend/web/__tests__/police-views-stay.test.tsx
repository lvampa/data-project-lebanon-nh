import '@testing-library/jest-dom/vitest'
import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { StayChart } from '@/components/police-views/busy-times-view'
import type { StayRow } from '@/lib/police-views/findings'

const row = (label: string, typical: number): StayRow => ({
  type: label.toUpperCase(),
  label,
  typical,
  low: typical - 5,
  high: typical + 10,
  n: 312,
})

const CALLS = new Array(30).fill(24)

describe('StayChart', () => {
  it('names the longest and the quickest kinds of call', () => {
    render(<StayChart rows={[row('Welfare check', 40), row('Traffic stop', 8)]} calls={CALLS} />)

    expect(screen.getByText(/Police typically spend/)).toHaveTextContent(
      'Police typically spend 24 minutes at a call. Of the 2 most common kinds of call, welfare check takes the longest, about 40 minutes, and traffic stop is the quickest, about 8.',
    )
  })

  it('agrees the verb with a plural label', () => {
    render(<StayChart rows={[row('Fire alarms', 30), row('Arrest', 5)]} calls={CALLS} />)

    expect(screen.getByText(/Police typically spend/)).toHaveTextContent(
      'fire alarms take the longest, about 30 minutes, and arrest is the quickest',
    )
  })

  it('uses the count of rows shown, and one kind reads on its own', () => {
    render(<StayChart rows={[row('Welfare check', 40)]} calls={CALLS} />)

    expect(screen.getByText(/Police typically spend/)).toHaveTextContent(
      'The most common kind of call, welfare check, takes about 40 minutes.',
    )
  })

  it('says call, not visit, in the bar tooltip and label', () => {
    render(<StayChart rows={[row('Welfare check', 24)]} calls={CALLS} />)

    const bar = screen.getByRole('img', { name: 'Welfare check: typical call 24 minutes' })
    expect(bar).toHaveAttribute(
      'data-tip',
      'Typical call 24 min.\nHalf of calls take 19 to 34 min.\nFrom 312 timed entries.',
    )
  })

  it('explains time on scene in the footnote', () => {
    render(<StayChart rows={[row('Welfare check', 24)]} calls={CALLS} />)

    expect(screen.getByText(/From when officers arrive to when they leave/)).toHaveTextContent(
      "Paperwork isn't counted, and neither are paid details",
    )
  })

  it('asks for more timed calls when there are too few', () => {
    render(<StayChart rows={[]} calls={[]} />)

    expect(screen.getByText('Not enough timed calls with these filters.')).toBeInTheDocument()
  })
})
