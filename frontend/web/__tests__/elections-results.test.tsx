import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ElectionResults } from '@/components/elections/election-results'
import { ElectionsView } from '@/components/elections/elections-view'
import { ELECTIONS_DATA } from '../scripts/sample/elections-data'
import { summarizeQuestion, summarizeRace } from '@/lib/elections/results'
import type { Election, ElectionsFile, Question, Race } from '@/lib/elections/types'
import { ready } from './ready'

vi.mock('maplibre-gl', () => ({
  setWorkerUrl: () => {},
  Map: class {
    on() {}
    remove() {}
  },
  Marker: class {},
}))

// Made-up names and numbers, in the shape the export writes.
const atLarge: Race = {
  office: 'City Council At-Large',
  seats: 2,
  term: '3 year term',
  candidates: [
    ['Candidate A', [100, 110, 120]],
    ['Write-in', [900, 900, 900]],
    ['Candidate B', [200, 210, 220]],
    ['Candidate C', [150, 160, 170]],
  ],
}
const oneWard: Race = {
  office: 'City Council Ward 2',
  seats: 1,
  term: '',
  candidates: [['Candidate D', [null, 40, null]]],
}
const question: Question = {
  name: 'ARTICLE 2',
  text: null,
  threshold: 0.6,
  yes: [30, 20, 10],
  no: [10, 20, 10],
}
const city: Election = {
  date: '2026-03-10',
  kind: 'city',
  missing: 'No counts.',
  races: [atLarge, oneWard],
  questions: [question],
}

const card = (name: string) => screen.getByRole('heading', { name }).closest('article')!
const cells = (row: HTMLElement) =>
  within(row)
    .getAllByRole('cell')
    .map((cell) => cell.textContent)

describe('summarizeRace', () => {
  it('gives each seat to the top named candidates, never to the write-in sum', () => {
    const { ordered, margin } = summarizeRace(atLarge)

    expect(ordered.map((r) => [r.name, r.total, r.won])).toEqual([
      ['Candidate B', 630, true],
      ['Candidate C', 480, true],
      ['Candidate A', 330, false],
      ['Write-in', 2700, false],
    ])
    expect(margin).toBe(150)
  })

  it('marks nobody who is tied with the first to miss out', () => {
    const { ordered, margin } = summarizeRace({
      ...atLarge,
      candidates: [
        ['Candidate A', [5, 0, 0]],
        ['Candidate B', [9, 0, 0]],
        ['Candidate C', [5, 0, 0]],
      ],
    })

    expect(ordered.filter((r) => r.won).map((r) => r.name)).toEqual(['Candidate B'])
    expect(margin).toBe(0)
  })

  it('calls a race with no more candidates than seats uncontested, with no margin', () => {
    expect(summarizeRace(oneWard)).toMatchObject({ uncontested: true, margin: null })
  })
})

describe('the clerk results', () => {
  const elections = ELECTIONS_DATA.elections
  const races = elections.flatMap((e) => e.races ?? [])

  it('has races and questions for the twelve city elections, and no others', () => {
    const published = elections.filter((e) => e.races || e.questions)

    expect(published).toHaveLength(12)
    expect(new Set(published.map((e) => e.kind))).toEqual(new Set(['city']))
    expect(races).toHaveLength(174)
    expect(elections.flatMap((e) => e.questions ?? [])).toHaveLength(115)
  })

  it('renders every election without repeating a row key', () => {
    const log = vi.spyOn(console, 'error')
    for (const election of elections) {
      render(<ElectionResults election={ready(election)} />).unmount()
    }
    expect(log).not.toHaveBeenCalled()
    log.mockRestore()
  })

  it('does not call a race with only write-ins uncontested', () => {
    const onlyWriteIns = races.filter((r) => r.candidates.every(([name]) => name === 'Write-in'))

    expect(onlyWriteIns.length).toBeGreaterThan(0)
    for (const race of onlyWriteIns) {
      const { uncontested, margin, ordered } = summarizeRace(race)
      expect([uncontested, margin, ordered.some((r) => r.won)]).toEqual([false, null, false])
    }
  })
})

describe('summarizeQuestion', () => {
  it('needs more than half for a majority, and at least the share for a larger one', () => {
    const even = { ...question, yes: [5, 0, 0], no: [5, 0, 0] } satisfies Question
    const threeFifths = { ...question, yes: [6, 0, 0], no: [4, 0, 0] } satisfies Question

    expect(summarizeQuestion({ ...even, threshold: 0.5 }).passed).toBe(false)
    expect(summarizeQuestion(threeFifths).passed).toBe(true)
    expect(summarizeQuestion({ ...even, threshold: null }).passed).toBeNull()
  })
})

describe('the results section', () => {
  it('lists each candidate by ward and total, and marks both winners of two seats', () => {
    render(<ElectionResults election={ready(city)} />)
    const race = card('City Council At-Large')

    expect(race).toHaveTextContent('3 year term · 2 seats')
    expect(within(race).getAllByRole('img', { name: 'Won' })).toHaveLength(2)
    const rows = within(race).getAllByRole('row').slice(1)
    expect(cells(rows[0])).toEqual(['Candidate B', '200', '210', '220', '630'])
    expect(cells(rows[3])).toEqual(['Write-in votes', '900', '900', '900', '2,700'])
  })

  it('shows a dash for a ward the race was not on', () => {
    render(<ElectionResults election={ready(city)} />)
    const rows = within(card('City Council Ward 2')).getAllByRole('row')

    expect(cells(rows[1])).toEqual(['Candidate D', '-', '40', '-', '40'])
  })

  it('shows a question as yes against no, by ward and total', () => {
    render(<ElectionResults election={ready(city)} />)
    const article = card('Article 2')
    const rows = within(article).getAllByRole('row')

    expect(cells(rows[1])).toEqual(['Yes', '30', '20', '10', '60'])
    expect(cells(rows[2])).toEqual(['No', '10', '20', '10', '40'])
    expect(article).toHaveTextContent('Passed')
    expect(article).toHaveTextContent('60.0% yes · needed 60% yes')
  })

  it("shows a state race as Lebanon's votes, with its primary ballot and no winner", () => {
    const governor = (ballot?: string) => ({
      office: 'Governor',
      seats: 1,
      term: '',
      ...(ballot ? { ballot } : {}),
      candidates: [
        ['Candidate A', [30, 20, 10]],
        ['Candidate B', [10, 10, 10]],
      ] as Race['candidates'],
    })
    render(
      <ElectionResults
        election={ready<Election>({
          date: '2026-09-08',
          kind: 'primary',
          missing: 'x',
          races: [governor('Democratic'), governor('Republican')],
        })}
      />,
    )
    const races = screen.getByRole('region', { name: 'Elected Official Race Results' })

    expect(within(races).getByText('Democrat')).toBeVisible()
    expect(within(races).getByText('Republican')).toBeVisible()
    expect(within(races).getAllByText('Lebanon only')).toHaveLength(2)
    expect(within(races).queryByRole('img', { name: 'Won' })).not.toBeInTheDocument()
    expect(within(races).getByText(/no winner is marked here/)).toBeVisible()
  })

  it('says a city election with nothing on file is not published yet', () => {
    render(
      <ElectionResults
        election={ready<Election>({ date: '2090-03-10', kind: 'city', missing: 'x' })}
      />,
    )

    expect(
      screen.getAllByText("Results for this election aren't published here yet."),
    ).toHaveLength(3)
  })

  it('says so when the election has no races or questions', () => {
    render(
      <ElectionResults
        election={ready<Election>({ date: '2026-09-08', kind: 'primary', missing: 'x' })}
      />,
    )

    expect(screen.getAllByText('No results here for this election.')).toHaveLength(3)
    expect(screen.queryByRole('article')).not.toBeInTheDocument()
  })
})

describe('the picker', () => {
  it('shows the results of the election it picks', async () => {
    const user = userEvent.setup()
    const real = ELECTIONS_DATA
    const data: ElectionsFile = {
      ...real,
      elections: real.elections.map((e) =>
        e.date === '2026-03-10' ? { ...e, races: [atLarge] } : e,
      ),
    }
    render(<ElectionsView file={ready(data)} />)

    const picker = within(screen.getByRole('complementary', { name: 'Election' }))
    await user.click(picker.getByRole('tab', { name: '2025' }))
    await user.click(picker.getByRole('tab', { name: '2026' }))
    await user.click(picker.getByRole('button', { name: /City \(March\) · Mar 10/ }))
    const results = screen.getByRole('region', { name: 'Elected Official Race Results' })

    expect(
      within(results).getByRole('heading', { name: 'City Council At-Large' }),
    ).toBeInTheDocument()
  })
})
