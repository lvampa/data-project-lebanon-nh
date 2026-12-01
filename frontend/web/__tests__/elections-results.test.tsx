import '@testing-library/jest-dom/vitest'
import { describe, expect, it } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { SampleResults } from '@/components/elections/sample-results'
import { summarizeQuestion, summarizeRace } from '@/lib/elections/results'
import { SAMPLE_QUESTIONS, SAMPLE_RACES } from '@/lib/elections/sample'

const race = (office: string) => SAMPLE_RACES.find((r) => r.office === office)!

describe('race results', () => {
  it('marks the top seats as winners and puts write-ins last', () => {
    const { ordered } = summarizeRace(race('City Council, At-large'))

    expect(ordered.map((r) => [r.name, r.won])).toEqual([
      ['Candidate C', true],
      ['Candidate D', true],
      ['Candidate E', false],
      ['Write-in', false],
    ])
  })

  it('measures the last seat won against the first loser', () => {
    const { margin } = summarizeRace(race('City Council, At-large'))

    expect(margin?.votes).toBe(175 + 230 + 248 - (160 + 226 + 210))
    expect(margin?.points).toBeGreaterThan(0)
  })

  it('calls a race with no more candidates than seats uncontested, with no margin', () => {
    const { uncontested, margin } = summarizeRace(race('City Council, Ward 2'))

    expect(uncontested).toBe(true)
    expect(margin).toBeNull()
  })

  it('passes a question that clears its threshold, and fails one that does not', () => {
    expect(summarizeQuestion(SAMPLE_QUESTIONS[0]).passed).toBe(true)
    expect(summarizeQuestion(SAMPLE_QUESTIONS[1]).passed).toBe(false)
  })
})

describe('the results section', () => {
  it('says it is sample data, in a badge and in a sentence', () => {
    render(<SampleResults />)

    expect(screen.getByText('Sample data')).toBeInTheDocument()
    expect(screen.getByText(/made up to show the layout/)).toBeInTheDocument()
  })

  it('shows a card for every sample race and question, with Uncontested and Full text not published', () => {
    render(<SampleResults />)

    expect(screen.getAllByRole('article')).toHaveLength(
      SAMPLE_RACES.length + SAMPLE_QUESTIONS.length,
    )
    // Ward 2 and the library trustee each have one candidate for one seat.
    expect(screen.getAllByText('Uncontested')).toHaveLength(2)
    expect(screen.getByText('Full text not published.')).toBeInTheDocument()
    const first = screen.getByRole('heading', { name: 'Charter amendment 1' }).closest('article')!
    expect(within(first).getByText('✓ Passed')).toBeInTheDocument()
    expect(within(first).getByText(/needed a majority/)).toBeInTheDocument()
  })

  it('shows the winners with a check', () => {
    render(<SampleResults />)
    const card = screen.getByRole('heading', { name: 'City Council, At-large' }).closest('article')!

    expect(within(card).getAllByRole('img', { name: 'Won' })).toHaveLength(2)
    expect(within(card).getByText(/Last seat won by/)).toBeInTheDocument()
  })
})
