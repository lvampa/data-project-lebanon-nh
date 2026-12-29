import '@testing-library/jest-dom/vitest'
import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ElectionsHeader } from '@/components/elections/elections-view'
import { FullResults } from '@/components/elections/full-results'
import { yesReach, type QuestionEntry } from '@/lib/elections/questions'
import type { ElectionsFile, Question } from '@/lib/elections/types'
import { ELECTIONS_DATA } from '../scripts/sample/elections-data'
import { ready } from './ready'

const question = (body: Question['body']): Question => ({
  name: `Question for ${body}`,
  body,
  text: null,
  threshold: 0.5,
  yes: [100, 100, 100],
  no: [50, 50, 50],
})

const entry = (date: string, checklist: number | null): QuestionEntry => ({
  id: 'q',
  date,
  kind: 'city',
  question: question('city'),
  passed: true,
  sample: false,
  checklist,
})

const population = {
  years: [2024, 2025],
  places: [{ name: 'Lebanon', values: [10_000, 15_000] }],
}

describe('yes votes as a share of each group', () => {
  it('divides the yes votes by the votes cast, the checklist and the residents', () => {
    expect(yesReach(entry('2025-03-11', 3_000), population)).toEqual({
      yes: 300,
      ofVotes: 300 / 450,
      ofRegistered: 0.1,
      ofResidents: 0.02,
      residentsYear: 2025,
    })
  })

  it('uses the latest estimate before a newer election', () => {
    expect(yesReach(entry('2026-03-10', 3_000), population).residentsYear).toBe(2025)
  })

  it('leaves a share empty when its count is not on record', () => {
    const reach = yesReach(entry('2015-03-10', null), population)
    expect(reach.ofRegistered).toBeNull()
    expect(reach.ofResidents).toBeNull()
  })
})

describe('the ballot questions table', () => {
  const file: ElectionsFile = {
    ...ELECTIONS_DATA,
    elections: [
      {
        date: '2090-03-14',
        kind: 'city',
        wards: [
          { checklist: 1_000, ballots: 500 },
          { checklist: 1_000, ballots: 500 },
          { checklist: 1_000, ballots: 500 },
        ],
        questions: [question('city'), question('school')],
      },
    ],
  }

  it('shows the yes count and its shares in their own columns', () => {
    render(<FullResults file={ready(file)} />)
    const row = screen.getByText('Question for city').closest('tr')!
    expect(row).toHaveTextContent('300')
    expect(row).toHaveTextContent('66.7%')
    expect(row).toHaveTextContent('10.0%')
  })

  it('shows the share each question needed to pass', () => {
    render(<FullResults file={ready(file)} />)
    expect(screen.getByText('Question for city').closest('tr')).toHaveTextContent(
      'Needed a majority',
    )
  })

  it('filters by who asked the question', async () => {
    const user = userEvent.setup()
    render(<FullResults file={ready(file)} />)
    await user.click(screen.getByRole('combobox', { name: 'Level' }))
    await user.click(await screen.findByRole('option', { name: 'School district' }))
    expect(screen.queryByText('Question for city')).not.toBeInTheDocument()
  })
})

describe('the elections header', () => {
  it('links each section it is given', () => {
    render(
      <ElectionsHeader
        sections={[
          { id: 'turnout-heading', label: 'Voter Turnout by Ward' },
          { id: 'voters-heading', label: 'Voter Turnout Over Time' },
        ]}
      />,
    )
    const nav = screen.getByRole('navigation', { name: 'On this page' })
    expect(nav.querySelectorAll('a')).toHaveLength(2)
    expect(screen.getByRole('link', { name: 'Voter Turnout Over Time' })).toHaveAttribute(
      'href',
      '#voters-heading',
    )
  })
})
