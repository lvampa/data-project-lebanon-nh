import '@testing-library/jest-dom/vitest'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { electionsFileSchema, officialsBlockSchema, questionSchema } from '@project/ui/lib/schemas'
import { ElectionsView } from '@/components/elections/elections-view'
import { OfficialsView } from '@/components/elections/officials-view'
import { QuestionView } from '@/components/elections/question-view'
import { FullResults } from '@/components/elections/full-results'
import { allResults } from '@/lib/elections/full-results'
import { ELECTIONS_DATA } from '../scripts/sample/elections-data'
import { OFFICIALS_STUB } from '../scripts/sample/officials-stub'
import { SAMPLE_QUESTIONS } from '../scripts/sample/questions-stub'
import { buildElections } from '../scripts/sample/elections'
import { howTheyGotTheSeat, monthsLeft } from '@/lib/elections/officials'
import { ElectionResults } from '@/components/elections/election-results'
import {
  allQuestions,
  findQuestion,
  raceAnchor,
  raceAnchorFor,
  raceAnchors,
} from '@/lib/elections/questions'
import type { Official, Question, Race } from '@/lib/elections/types'
import { isCounted } from '@/lib/elections/turnout'
import { ready } from './ready'

vi.mock('maplibre-gl', () => ({
  setWorkerUrl: () => {},
  Map: class {
    on() {}
    remove() {}
  },
  Marker: class {},
}))

const data = ELECTIONS_DATA
const NOW = new Date(2026, 11, 5)
const row = (cells: HTMLElement) =>
  within(cells)
    .getAllByRole('cell')
    .map((c) => c.textContent)

describe('time left', () => {
  it('is whole months from this month to the month the term ends', () => {
    expect(monthsLeft('2027-03', NOW)).toBe(3)
    expect(monthsLeft('2028-03', NOW)).toBe(15)
    expect(monthsLeft('2026-12', NOW)).toBe(0)
    expect(monthsLeft('2026-03', NOW)).toBe(-9)
    expect(monthsLeft('2027-03', new Date(2027, 2, 31))).toBe(0)
  })
})

describe('how they got the seat', () => {
  const base: Official = {
    body: 'City Council',
    seat: 'Ward 1',
    holder: 'Councilor A',
    role: null,
    term_ends: '2027-03',
    how: 'elected',
    race: { date: '2025-03-11', office: 'Ward 1 Councilor', margin: null, uncontested: true },
  }

  it('says unopposed, the margin and a write-in in words', () => {
    expect(howTheyGotTheSeat(base)).toBe('Won March 2025, unopposed')
    expect(
      howTheyGotTheSeat({ ...base, race: { ...base.race!, uncontested: false, margin: 1158 } }),
    ).toBe('Won March 2025 by 1,158 votes')
    const close = { ...base.race!, uncontested: false }
    expect(howTheyGotTheSeat({ ...base, race: { ...close, margin: 0 } })).toBe(
      'Tied for the last seat in March 2025',
    )
    expect(howTheyGotTheSeat({ ...base, race: { ...close, margin: 1 } })).toBe(
      'Won March 2025 by 1 vote',
    )
    expect(howTheyGotTheSeat({ ...base, how: 'write-in', holder: null, race: null })).toBe(
      'Filled by write-in, name not published by the clerk',
    )
  })
})

describe('the officials page', () => {
  it('groups the seats under City and School District, with ward officers folded out', () => {
    render(<OfficialsView elections={data.elections} block={OFFICIALS_STUB} now={NOW} />)

    const groups = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)
    expect(groups).toEqual(['City', 'School District'])
    const bodies = screen
      .getAllByRole('heading', { level: 3 })
      .map((h) => h.textContent?.split(' ·')[0])
    expect(bodies).toEqual([
      'City Council',
      'Library Board of Trustees',
      'School Board',
      'Ward Officers',
    ])
  })

  it('is labeled sample data, with a write-in said in words and the time left per seat', () => {
    render(<OfficialsView elections={data.elections} block={OFFICIALS_STUB} now={NOW} />)

    expect(screen.getByRole('heading', { level: 1, name: 'Who Represents Lebanon' })).toBeVisible()
    expect(screen.getByText('Sample data')).toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: 'Role' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /School Board/ })).toHaveTextContent('1 seat')
    // Each seat is in the table and in a phone card. CSS shows one, and jsdom has both.
    expect(screen.getAllByText('Filled by write-in, name not published by the clerk')).toHaveLength(
      2,
    )
    const council = screen.getByRole('heading', { name: /City Council/ }).closest('section')!
    const first = within(council)
      .getAllByRole('row')
      .find((r) => r.textContent?.includes('Councilor A'))!
    expect(row(first).slice(0, 4)).toEqual(['Ward 1', 'Councilor A', 'March 2027', '3 mo'])
  })

  it('names its sources in a fold-out that links to About the data', () => {
    render(<OfficialsView elections={data.elections} block={OFFICIALS_STUB} now={NOW} />)

    const about = screen.getByText('About these numbers').closest('details')!
    const links = within(about)
      .getAllByRole('link')
      .map((a) => a.getAttribute('href'))
    // The caveat is in the intro, where a reader sees it before the first table.
    expect(screen.getByText(/Resignations and appointments since/).closest('details')).toBeNull()
    expect(links).toEqual(['https://www.lebanonnh.gov/592/Election-Results', '/about#elections'])
  })

  it('shows the note under the holder it belongs to, in muted text, in the fold-out too', () => {
    render(<OfficialsView elections={data.elections} block={OFFICIALS_STUB} now={NOW} />)

    const [note] = screen.getAllByText(
      "Elected in 2026 to refill one seat. The clerk's results don't say whose.",
    )
    expect(note.closest('details')).not.toBeNull()
    expect(note.closest('td')).toHaveTextContent(/^Supervisor A/)
    expect(note).toHaveClass('text-muted-foreground')
  })

  it('shows a note in the main tables as well', () => {
    const block = OFFICIALS_STUB
    const official = { ...block.officials[0], note: 'A placeholder note.' }
    render(
      <OfficialsView
        elections={data.elections}
        block={{ ...block, officials: [official] }}
        now={NOW}
      />,
    )

    expect(screen.getAllByText('A placeholder note.')[0].closest('td')).toHaveTextContent(
      /^Councilor A/,
    )
  })

  it('says Ended for a term whose month has passed', () => {
    const block = {
      ...OFFICIALS_STUB,
      officials: [{ ...OFFICIALS_STUB.officials[0], term_ends: '2026-03' }],
    }
    render(<OfficialsView elections={data.elections} block={block} now={NOW} />)

    expect(screen.getByText('Ended')).toBeInTheDocument()
  })

  it('links an elected seat to its race on the Elections page', () => {
    render(<OfficialsView elections={data.elections} block={OFFICIALS_STUB} now={NOW} />)

    expect(screen.getAllByRole('link', { name: 'Won March 2025, unopposed' })[0]).toHaveAttribute(
      'href',
      `/elections#${raceAnchor('2025-03-11', 'Ward 1 Councilor')}`,
    )
    expect(raceAnchor('2025-03-11', 'Ward 1 Councilor')).toBe('race-2025-03-11-ward-1-councilor')
  })

  it("highlights the picked ward's seats and the at-large seats", async () => {
    const user = userEvent.setup()
    const { container } = render(
      <OfficialsView elections={data.elections} block={OFFICIALS_STUB} now={NOW} />,
    )
    expect(container.querySelectorAll('[data-mine]')).toHaveLength(0)

    await user.click(screen.getByRole('tab', { name: 'Ward 2' }))

    const mine = [...container.querySelectorAll('[data-mine]')].map((r) => r.textContent)
    // Ward 2's seat, the two at-large seats, and Ward 2's moderator in the fold-out.
    expect(mine).toHaveLength(4)
    expect(mine.join('|')).toContain('Councilor B')
    expect(mine.join('|')).toContain('Councilor C')
    expect(mine.join('|')).not.toContain('Councilor A')
  })

  it('keeps ward officers in a closed fold-out, and links state and federal to the city', () => {
    render(<OfficialsView elections={data.elections} block={OFFICIALS_STUB} now={NOW} />)

    const fold = screen.getByText('Ward Officers', { selector: 'summary' }).closest('details')!
    expect(fold).not.toHaveAttribute('open')
    expect(within(within(fold).getByRole('table')).getByText('Moderator A')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'State and federal representatives' })).toHaveAttribute(
      'href',
      'https://www.lebanonnh.gov/586',
    )
  })
})

describe('a ballot question page', () => {
  const real = allQuestions(data)
  const noThreshold = real.find((e) => e.question.threshold === null)!
  const withThreshold = real.find((e) => e.question.threshold !== null)!
  const sampleData = buildElections()
  const sample = findQuestion(sampleData, 'sample-article')!

  it('says the wording is not on record, and shows no result without a threshold', () => {
    render(<QuestionView id={noThreshold.id} data={data} />)

    expect(
      screen.getByText(/^Wording not added yet\. It is on the sample ballot\./),
    ).toBeInTheDocument()
    expect(
      screen.getByText("Result not shown: the share needed to pass isn't on record."),
    ).toBeInTheDocument()
    expect(screen.queryByText('Passed')).not.toBeInTheDocument()
    expect(screen.queryByText('Failed')).not.toBeInTheDocument()
  })

  it('shows passed or failed, with a word, once a threshold is on record', () => {
    render(<QuestionView id={withThreshold.id} data={data} />)

    expect(screen.getByText(withThreshold.passed ? 'Passed' : 'Failed')).toBeInTheDocument()
    expect(screen.getByText(/^Needed:/)).toBeInTheDocument()
  })

  it('keeps the sample page on a date no real election has', () => {
    render(<QuestionView id={sample.id} data={sampleData} />)

    expect(sample.date).toBe('2099-01-01')
    expect(data.elections.some((e) => e.date === sample.date)).toBe(false)
    expect(screen.getByText(/January 1, 2099/)).toBeInTheDocument()
  })

  it('shows every sample field, labeled sample data', () => {
    render(<QuestionView id={sample.id} data={sampleData} />)

    expect(screen.getByRole('heading', { level: 1, name: 'Sample Article' })).toBeInTheDocument()
    expect(screen.getByText('School district')).toBeInTheDocument()
    expect(screen.getByText('Sample data')).toBeInTheDocument()
    expect(screen.getByText('Passed')).toBeInTheDocument()
    expect(screen.getByText('Needed: a majority, from the ballot')).toBeInTheDocument()
    expect(screen.getByText('$400,000. Funding: Year-end surplus.')).toBeInTheDocument()
    expect(screen.getByText('School Board, 9 to 0')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Sample ballot (PDF)' })).toBeInTheDocument()
  })

  it('puts the ballot wording first, then the summary with its AI label and warning', () => {
    render(<QuestionView id={sample.id} data={sampleData} />)

    const wording = screen.getByRole('heading', { name: 'Ballot Wording' })
    const summary = screen.getByRole('region', { name: 'AI summary' })
    expect(wording.compareDocumentPosition(summary) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByText(/To see if the school district/)).toBeVisible()
    // The mark is outside the fold-out, so it is read without opening anything.
    const mark = within(summary).getByText('AI summary, unverified')
    expect(mark.closest('details')).toBeNull()
    expect(mark).toBeVisible()
    expect(summary).toHaveTextContent('moves surplus into a reserve fund')
    expect(summary).toHaveTextContent('Read the ballot wording above for the exact text.')
  })

  it('shows no AI summary where there is no wording to check it against', () => {
    const noWording: Question = { ...sample.question, id: 'x', text: null }
    const file = {
      ...data,
      elections: data.elections.map((e) =>
        e.date === '2026-03-10' ? { ...e, questions: [noWording] } : e,
      ),
    }
    render(<QuestionView id="x" data={file} />)

    expect(screen.queryByRole('region', { name: 'AI summary' })).not.toBeInTheDocument()
    expect(screen.queryByText(/building reserve fund/)).not.toBeInTheDocument()
  })

  it('puts the state sample on a state election, and the others on a city one', () => {
    expect(findQuestion(sampleData, 'sample-amendment')!.kind).toBe('general')
    expect(findQuestion(sampleData, 'sample-article')!.kind).toBe('city')
  })

  it("shows Lebanon's vote on a state question, and never passed or failed", () => {
    render(<QuestionView id="sample-amendment" data={sampleData} />)

    expect(screen.getByRole('heading', { name: "Lebanon's Vote" })).toBeInTheDocument()
    expect(screen.getByText('State')).toBeInTheDocument()
    expect(
      screen.getByText("A statewide vote decides this question. These are Lebanon's votes."),
    ).toBeInTheDocument()
    expect(screen.queryByText('Passed')).not.toBeInTheDocument()
    expect(screen.queryByText('Failed')).not.toBeInTheDocument()
  })

  it('leaves out the cost, effect and recommendation a question does not have, with no dash', () => {
    render(<QuestionView id={noThreshold.id} data={data} />)

    for (const title of ['What It Costs', 'Takes Effect', 'Recommended By', 'Ballot Wording']) {
      expect(screen.queryByRole('heading', { name: title })).not.toBeInTheDocument()
    }
  })

  it('says so for an id it does not have', () => {
    render(<QuestionView id="nope" data={data} />)

    expect(
      screen.getByRole('heading', { name: 'No ballot question with that ID' }),
    ).toBeInTheDocument()
  })
})

async function choose(user: ReturnType<typeof userEvent.setup>, filter: string, option: string) {
  await user.click(screen.getByRole('combobox', { name: filter }))
  await user.click(await screen.findByRole('option', { name: option }))
}

describe('full election data', () => {
  const entries = allQuestions(data)
  const rows = allResults(data)

  it('lists every race and question, 20 a page, with no sample question', () => {
    render(<FullResults file={ready(data)} />)

    expect(screen.getByRole('heading', { name: 'Full Election Data' })).toBeInTheDocument()
    expect(screen.queryByText('Sample data')).not.toBeInTheDocument()
    expect(rows.filter((r) => r.type === 'race').length).toBeGreaterThan(0)
    expect(rows.filter((r) => r.type === 'question')).toHaveLength(entries.length)
    expect(
      screen.getByText(new RegExp(`· Page 1 of ${Math.ceil(rows.length / 20)}$`)),
    ).toHaveTextContent(`${rows.length.toLocaleString('en-US')} results`)
    expect(screen.getAllByRole('row')).toHaveLength(1 + 20)
    expect(screen.getByRole('button', { name: /Previous/ })).toBeDisabled()
  })

  it('filters from the column headers, and says when nothing matches', async () => {
    const user = userEvent.setup()
    render(<FullResults file={ready(data)} />)

    await user.click(screen.getByRole('button', { name: /Next/ }))
    expect(screen.getByText(/· Page 2 of/)).toBeInTheDocument()
    await choose(user, 'Rows per page', '50')
    expect(screen.getAllByRole('row')).toHaveLength(1 + Math.min(rows.length, 50))
    expect(screen.getByText(/· Page 1 of/)).toBeInTheDocument()
    await choose(user, 'Result', 'Failed')
    const failed = entries.filter((e) => e.passed === false)
    expect(screen.getAllByRole('row')).toHaveLength(1 + Math.min(failed.length, 50))
    expect(screen.getByText(/· Page 1 of/)).toBeInTheDocument()

    const years = [...new Set(entries.map((e) => e.date.slice(0, 4)))]
    const noFailures = years.find((y) => !failed.some((e) => e.date.startsWith(y)))
    expect(noFailures).toBeDefined()
    await choose(user, 'Year', noFailures!)
    expect(screen.getByText('Nothing matches those filters.')).toBeInTheDocument()
  })

  it('marks a city winner, and only the leader in Lebanon for a state race', () => {
    const file = {
      ...data,
      elections: [
        {
          date: '2090-11-07',
          kind: 'general' as const,
          missing: 'x',
          races: [
            {
              office: 'Governor',
              seats: 1,
              term: '',
              candidates: [
                ['Candidate A', [3, 3, 3]],
                ['Candidate B', [1, 1, 1]],
              ] as Race['candidates'],
            },
          ],
        },
      ],
    }
    render(<FullResults file={ready(file)} />)

    const row = screen.getByText('Governor').closest('tr')!
    expect(row).toHaveTextContent('Candidate ALed in Lebanon')
    expect(within(row).queryByRole('img', { name: 'Won' })).not.toBeInTheDocument()
    expect(within(row).getByText('State')).toBeInTheDocument()
  })

  it('filters by level, and shows a question under its heading only', async () => {
    const user = userEvent.setup()
    const q = (body: 'city' | 'school' | 'state', extra?: Partial<Question>): Question => ({
      name: `Question for ${body}`,
      body,
      text: 'Wording.',
      threshold: 0.5,
      yes: [2, 2, 2],
      no: [1, 1, 1],
      ...extra,
    })
    const file = {
      ...data,
      elections: [
        {
          date: '2090-11-07',
          kind: 'general' as const,
          missing: 'x',
          questions: [q('city'), q('school', { ai_summary: 'A plain summary.' }), q('state')],
        },
      ],
    }
    render(<FullResults file={ready(file)} />)

    const school = screen.getByText('Question for school').closest('tr')!
    // The first cell holds the ballot's heading and nothing else.
    expect(within(school).getAllByRole('cell')[0].textContent).toBe('Question for school')
    const state = screen.getByText('Question for state').closest('tr')!
    expect(state).not.toHaveTextContent('Passed')
    expect(state).toHaveTextContent('Statewide vote')

    await choose(user, 'Level', 'State')
    expect(screen.getAllByRole('row')).toHaveLength(1 + 1)
    expect(screen.getByText('Question for state')).toBeInTheDocument()
  })

  it('gives every question its own id', () => {
    expect(new Set(entries.map((e) => e.id)).size).toBe(entries.length)
  })
})

describe('race anchors', () => {
  it('follow the card when two spellings of an office slug alike', () => {
    const race = (office: string) => ({ office, seats: 1, term: '', candidates: [] })
    const elections = [
      {
        date: '2090-03-10',
        kind: 'city' as const,
        missing: 'x',
        races: [race('Ward 1 Sup. Of Checklist'), race('Ward 1 Sup. of Checklist')],
      },
    ]

    expect(
      raceAnchorFor(elections, { date: '2090-03-10', office: 'Ward 1 Sup. of Checklist' }),
    ).toBe('race-2090-03-10-ward-1-sup-of-checklist-2')
  })

  it('never hand out a suffix another office already has', () => {
    const anchors = raceAnchors('2090-03-10', ['Article 2', 'Article 2', 'Article 2 2'])

    expect(new Set(anchors).size).toBe(3)
  })

  it('give the second race of one office name the same anchor the page gives it', () => {
    const twice = data.elections.find((e) => {
      const offices = (e.races ?? []).map((r) => raceAnchor(e.date, r.office))
      return new Set(offices).size < offices.length
    })!
    const anchors = raceAnchors(
      twice.date,
      twice.races!.map((r) => r.office),
    )
    const secondAt = anchors.findIndex((a) => a.endsWith('-2'))

    const office = twice.races![secondAt].office
    const position = twice.races!.slice(0, secondAt + 1).filter((r) => r.office === office).length
    expect(raceAnchorFor(data.elections, { date: twice.date, office, position })).toBe(
      anchors[secondAt],
    )
  })

  it('send an official to the second race when the seat says position 2', () => {
    const block = OFFICIALS_STUB
    const official: Official = {
      ...block.officials[0],
      race: {
        date: '2025-03-11',
        office: 'Ward 1 Councilor',
        margin: 3,
        uncontested: false,
        position: 2,
      },
    }
    const race = { office: 'Ward 1 Councilor', seats: 1, term: '', candidates: [] }
    const elections = [
      { date: '2025-03-11', kind: 'city' as const, missing: 'x', races: [race, race] },
    ]
    render(
      <OfficialsView elections={elections} block={{ ...block, officials: [official] }} now={NOW} />,
    )

    expect(screen.getAllByRole('link', { name: /Won March 2025/ })[0]).toHaveAttribute(
      'href',
      '/elections#race-2025-03-11-ward-1-councilor-2',
    )
  })

  it('are unique in every election, even where the sheets spell an office two ways', () => {
    for (const election of data.elections) {
      const anchors = raceAnchors(
        election.date,
        (election.races ?? []).map((r) => r.office),
      )
      expect(new Set(anchors).size).toBe(anchors.length)
    }
  })

  it('exist on the page for every race the sample officials link to', () => {
    for (const official of OFFICIALS_STUB.officials) {
      if (!official.race) continue
      const election = data.elections.find((e) => e.date === official.race!.date)!
      expect((election.races ?? []).map((r) => r.office)).toContain(official.race.office)
    }
  })
})

describe('question links', () => {
  it('give two questions with one heading in an election different ids', () => {
    const q = (id?: string): Question => ({
      name: 'ARTICLE 2',
      text: null,
      threshold: 0.5,
      yes: [1, 1, 1],
      no: [1, 1, 1],
      id,
    })
    const election = {
      date: '2090-03-10',
      kind: 'city' as const,
      missing: 'x',
      questions: [q(), q()],
    }
    render(<ElectionResults election={ready(election)} />)

    const hrefs = screen
      .getAllByRole('link', { name: 'Details' })
      .map((a) => a.getAttribute('href'))
    expect(hrefs).toEqual([
      '/elections/question?id=2090-03-10-article-2',
      '/elections/question?id=2090-03-10-article-2-2',
    ])
  })
})

describe('the Elections page', () => {
  afterEach(() => {
    window.location.hash = ''
  })

  it('does not link to the officials page until the export has it', () => {
    render(<ElectionsView file={ready(data)} />)

    expect(screen.queryByRole('link', { name: 'Who Represents Lebanon' })).not.toBeInTheDocument()
  })

  it('puts school board races under School Board Results and the rest under the race results', () => {
    render(<ElectionsView file={ready(data)} />)

    const offices = (name: string) =>
      within(screen.getByRole('region', { name }))
        .getAllByRole('heading', { level: 3 })
        .map((h) => h.textContent ?? '')
    const school = offices('School Board Results')
    const city = offices('Elected Official Race Results')
    expect(school.length).toBeGreaterThan(0)
    expect(school.every((office) => /school/i.test(office))).toBe(true)
    expect(city.some((office) => /school/i.test(office))).toBe(false)
  })

  it("gives each winner's share of ballots and registered voters", () => {
    render(<ElectionsView file={ready(data)} />)

    const races = screen.getByRole('region', { name: 'Elected Official Race Results' })
    expect(within(races).getAllByText(/of (Ward \d )?registered voters/).length).toBeGreaterThan(0)
  })

  it('opens the election in a race link, and scrolls to that race', () => {
    const scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll
    window.location.hash = `#${raceAnchor('2025-03-11', 'Ward 1 Councilor')}`

    render(<ElectionsView file={ready(data)} />)

    const race = document.getElementById('race-2025-03-11-ward-1-councilor')
    expect(race).toBeInTheDocument()
    expect(scroll).toHaveBeenCalled()
  })

  it('opens a state election from a link to one of its races', () => {
    const general = data.elections.find((e) => e.kind === 'general' && isCounted(e))!
    const withRace = {
      ...data,
      elections: data.elections.map((e) =>
        e === general
          ? {
              ...e,
              races: [
                { office: 'Governor', seats: 1, term: '', candidates: [] as Race['candidates'] },
              ],
            }
          : e,
      ),
    }
    Element.prototype.scrollIntoView = vi.fn()
    window.location.hash = `#${raceAnchor(general.date, 'Governor')}`

    render(<ElectionsView file={ready(withRace)} />)

    expect(document.getElementById(raceAnchor(general.date, 'Governor'))).toBeInTheDocument()
  })

  it('scrolls to any other heading in the link, once the page has rendered', () => {
    const scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll
    window.location.hash = '#decided-heading'

    render(<ElectionsView file={ready(data)} />)

    expect(scroll.mock.contexts).toEqual([document.getElementById('decided-heading')])
  })
})

describe('the contract with the export', () => {
  it('accepts the checked-in data, the sample officials and the sample questions', () => {
    expect(electionsFileSchema.safeParse(data).success).toBe(true)
    expect(electionsFileSchema.safeParse(buildElections()).success).toBe(true)
    expect(officialsBlockSchema.safeParse(OFFICIALS_STUB).success).toBe(true)
    for (const { question } of SAMPLE_QUESTIONS) {
      expect(questionSchema.safeParse(question).success).toBe(true)
    }
  })
})

describe('a question that is not on record', () => {
  it.each(['sample-article', 'sample-amendment', 'no-such-question'])(
    'finds nothing for %s on the real data',
    (id) => {
      expect(findQuestion(data, id)).toBeUndefined()
    },
  )
})
