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
  it('names the longest and the quickest kinds of call in the plural', () => {
    render(<StayChart rows={[row('Welfare check', 40), row('Traffic stop', 8)]} calls={CALLS} />)

    expect(screen.getByText(/Police typically spend/)).toHaveTextContent(
      'Police typically spend 24 minutes at a call. Of the 2 most common kinds of call, welfare checks take the longest, about 40 minutes, and traffic stops are the quickest, about 8.',
    )
  })

  it.each([
    ['Business check, after hours', 'calls for business check, after hours'],
    ['Fire alarms', 'calls for fire alarms'],
    ['Helping a driver', 'calls for helping a driver'],
    ['Something suspicious', 'calls for something suspicious'],
    ['Unwanted person', 'calls for unwanted person'],
    ['Search', 'calls for search'],
    ['Arrest', 'arrests'],
    ['DUI arrest', 'DUI arrests'],
    ['MVA accident', 'MVA accidents'],
    ['Larceny', 'calls for larceny'],
    ['Burglary', 'calls for burglary'],
  ])('writes the label %s as "%s"', (label, written) => {
    render(<StayChart rows={[row(label, 30), row('Traffic stop', 5)]} calls={CALLS} />)

    expect(screen.getByText(/Police typically spend/)).toHaveTextContent(
      `${written} take the longest, about 30 minutes, and traffic stops are the quickest`,
    )
  })

  it('uses the count of rows shown, and one kind reads on its own', () => {
    render(<StayChart rows={[row('Welfare check', 40)]} calls={CALLS} />)

    expect(screen.getByText(/Police typically spend/)).toHaveTextContent(
      'Welfare checks, the most common kind of call, take about 40 minutes.',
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

describe('StayChart row labels', () => {
  it('puts no log text in a tooltip on the kind of call', () => {
    const { container } = render(
      <StayChart
        rows={[{ ...row('Welfare check', 24), type: 'EXAMPLE RAW TYPE' }]}
        calls={CALLS}
      />,
    )

    expect(container.innerHTML).not.toContain('EXAMPLE RAW TYPE')
    expect(container.innerHTML).not.toContain('In the log')
  })
})
