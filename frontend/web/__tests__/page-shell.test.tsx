import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import IncidentsPage from '@/app/incidents/page'
import PublicSafetyPage from '@/app/public-safety/page'
import { OfficialsScreen } from '@/components/elections/officials-screen'
import { ElectionsScreen } from '@/components/elections/elections-screen'
import { QuestionPage } from '@/components/elections/question-page'
import { BudgetView, MeetingsView, StaffView } from '@/components/government'
import { PopulationScreen } from '@/components/population/population-screen'
import { ParcelLoading, ParcelView } from '@/components/properties/parcel-view'
import { IncidentsFiltersFallback } from '@/components/incidents-filters'
import { PropertiesView } from '@/components/properties/properties-view'
import { Figure } from '@/components/data-status'
import { clearDataFileCache } from '@/components/use-data-file'
import { respond } from '../scripts/sample/respond'

let query = ''
vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn() }),
  usePathname: () => '/',
  useSearchParams: () => new URLSearchParams(query),
}))

// MapLibre needs a canvas.
vi.mock('@/components/elections/ward-map', () => ({ WardMap: () => null }))

const NOW = new Date('2026-12-22T11:00:00Z')
const never = () => new Promise<never>(() => {})

// Every file is still on its way.
const hold = () => vi.stubGlobal('fetch', vi.fn(never))

// One file fails and the rest arrive from the sample data.
function failOnly(filename: string) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const name = String(url).split('?')[0]
      if (name.endsWith(filename)) return { ok: false, status: 500, json: async () => null }
      const path = name.replace(/^.*?((?:properties\/)?[\w-]+\.json)$/, '$1')
      const answer = respond(path, undefined, NOW)
      return { ok: true, status: 200, json: async () => JSON.parse(answer.body ?? 'null') }
    }),
  )
}

const headings = (names: string[]) => {
  for (const name of names) {
    expect(screen.getByRole('heading', { name })).toBeInTheDocument()
  }
}
const section = (name: string) => screen.getByRole('heading', { name }).closest('section')!
const retryIn = (element: HTMLElement) =>
  within(element).queryByRole('button', { name: 'Try again' })
const hasError = (name: string) => retryIn(section(name)) !== null
const retries = () => screen.queryAllByRole('button', { name: 'Try again' })
const busy = (element: ParentNode) => element.querySelectorAll('[aria-busy="true"]')
const oneLoadingStatus = () =>
  expect(screen.getAllByRole('status', { name: 'Loading the data' })).toHaveLength(1)

beforeEach(() => {
  query = ''
  clearDataFileCache()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  window.history.replaceState(null, '', '/')
})

const PROPERTY_SECTIONS = [
  'Your Tax Bill',
  'How Assessments Compare with Sale Prices',
  'What Homes Sell For',
  'Who Owns Lebanon',
  'Land Use',
]
const ELECTION_SECTIONS = [
  'Voter Turnout by Ward',
  'Voter Turnout Over Time',
  'Elected Official Race Results',
  'School Board Results',
  'Ballot Question Results',
  'Full Election Data',
]

describe.each([
  ['public safety', PublicSafetyPage, 'Police Activity in Lebanon', []],
  ['incidents', IncidentsPage, 'Incidents', []],
  [
    'properties',
    PropertiesView,
    "Lebanon's Land and Buildings",
    ['Find a Property', ...PROPERTY_SECTIONS, "What's Being Built"],
  ],
  ['budget', BudgetView, 'City Budget', ['By Department']],
  ['staff', StaffView, 'City Staff', ['Directory', 'Departments']],
  ['meetings', MeetingsView, 'Board Meetings', ['Next 14 Days', 'How Often Each Board Meets']],
  ['population', PopulationScreen, "Lebanon's Population", []],
  ['elections', ElectionsScreen, 'Lebanon Election Data', ELECTION_SECTIONS],
  ['officials', OfficialsScreen, 'Who Represents Lebanon', []],
])('the %s page while loading', (_name, Page, title, sections) => {
  it('has its title and section headings, each waiting in place', () => {
    hold()
    const { container } = render(<Page />)

    expect(screen.getByRole('heading', { level: 1, name: title })).toBeInTheDocument()
    headings(sections)
    // "What's being built" is static, so it waits on nothing.
    for (const name of sections.filter((heading) => heading !== "What's Being Built")) {
      expect(busy(section(name))).toHaveLength(1)
    }
    expect(busy(container).length).toBeGreaterThan(0)
    oneLoadingStatus()
  })
})

describe('the parcel and question pages while loading', () => {
  it('keeps the link back on the parcel page', () => {
    hold()
    query = 'id=00/00/000//'
    render(<ParcelView />)

    expect(screen.getByRole('link', { name: '← All properties' })).toBeInTheDocument()
    expect(screen.getByText('Parcel 00/00/000//')).toBeInTheDocument()
    oneLoadingStatus()
  })

  it('keeps the link back and the eyebrow on the question page', () => {
    hold()
    render(<QuestionPage />)

    expect(screen.getByRole('link', { name: '← Elections' })).toBeInTheDocument()
    expect(screen.getByText('Ballot question')).toBeInTheDocument()
    expect(screen.getByRole('status', { name: 'Loading the data' })).toBeInTheDocument()
  })
})

describe('a failed file', () => {
  it('errors only the property search when the index fails', async () => {
    failOnly('properties/index.json')
    render(<PropertiesView />)

    await screen.findByRole('alert')
    await screen.findByRole('textbox', { name: 'Assessed value' })
    expect(retries()).toHaveLength(1)
    expect(hasError('Find a Property')).toBe(true)
  })

  it('errors every figure but the search when the summary fails, and says so once', async () => {
    failOnly('properties/summary.json')
    render(<PropertiesView />)

    await screen.findByRole('searchbox', { name: 'Search by address' })
    // The median tile has no heading, so it is one more than the headed sections.
    await vi.waitFor(() => expect(retries()).toHaveLength(PROPERTY_SECTIONS.length + 1))
    for (const name of PROPERTY_SECTIONS) expect(hasError(name)).toBe(true)
    expect(hasError('Find a Property')).toBe(false)
    expect(hasError("What's Being Built")).toBe(false)
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    expect(screen.queryByRole('heading', { name: 'The data did not load' })).not.toBeInTheDocument()
  })

  it('tries a shared file again for every section that reads it', async () => {
    failOnly('properties/summary.json')
    render(<PropertiesView />)
    const [retry] = await screen.findAllByRole('button', { name: 'Try again' })

    failOnly('nothing')
    await userEvent.setup().click(retry)

    await screen.findByRole('textbox', { name: 'Assessed value' })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(retries()).toHaveLength(0)
  })

  it.each([
    ['public safety', PublicSafetyPage, 'stats.json', 'Police Activity in Lebanon', 1],
    ['incidents', IncidentsPage, 'incidents.json', 'Incidents', 1],
    ['budget', BudgetView, 'budgets.json', 'City Budget', 2],
    ['staff', StaffView, 'staff.json', 'City Staff', 2],
    ['meetings', MeetingsView, 'meetings.json', 'Board Meetings', 2],
    ['population', PopulationScreen, 'elections.json', "Lebanon's Population", 1],
    ['elections', ElectionsScreen, 'elections.json', 'Lebanon Election Data', 6],
    ['officials', OfficialsScreen, 'elections.json', 'Who Represents Lebanon', 1],
  ])('leaves the title of the %s page', async (_name, Page, filename, title, panels) => {
    failOnly(filename)
    render(<Page />)

    await screen.findByRole('alert')
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    expect(retries()).toHaveLength(panels)
    expect(screen.getByRole('heading', { level: 1, name: title })).toBeInTheDocument()
  })

  it('leaves the link back on the question page', async () => {
    failOnly('elections.json')
    render(<QuestionPage />)

    await screen.findByRole('alert')
    expect(screen.getByRole('link', { name: '← Elections' })).toBeInTheDocument()
  })

  it('does not error the parcel page when only the address index fails', async () => {
    failOnly('properties/index.json')
    query = 'id=00/00/000//'
    render(<ParcelView />)

    await screen.findByRole('heading', { level: 1 })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('a line that holds a figure', () => {
  it.each([
    ['public safety', PublicSafetyPage, 'stats.json', /Updated/],
    ['meetings', MeetingsView, 'meetings.json', /Updated/],
    ['officials', OfficialsScreen, 'elections.json', /Who holds each elected seat/],
    ['elections', ElectionsScreen, 'elections.json', /^The (\.|loading)/],
  ])('is dropped from the %s page when its file fails', async (_name, Page, filename, line) => {
    failOnly(filename)
    render(<Page />)

    await screen.findByRole('alert')
    expect(screen.queryByText(line)).not.toBeInTheDocument()
  })

  it('says it is loading until the figure arrives, then shows it', () => {
    const { rerender } = render(<Figure value={null} className="min-w-16" />)
    expect(screen.getByText('loading')).toHaveClass('sr-only')

    rerender(<Figure value="Dec 22" className="min-w-16" />)
    expect(screen.getByText('Dec 22')).toBeInTheDocument()
    expect(screen.queryByText('loading')).not.toBeInTheDocument()
  })
})

describe('the police views', () => {
  it('asks for the activity only once the addresses are in', async () => {
    window.history.replaceState(null, '', '/public-safety?view=places')
    let arrive = () => {}
    const addressesArrive = new Promise<void>((resolve) => (arrive = resolve))
    const fetched = vi.fn(async (url: string) => {
      const path = String(url).split('?')[0].split('/').at(-1)!
      if (path === 'addresses.json') await addressesArrive
      if (path === 'activity.json') return never()
      const answer = respond(path, undefined, NOW)
      return { ok: true, status: 200, json: async () => JSON.parse(answer.body ?? 'null') }
    })
    const asked = (file: string) => fetched.mock.calls.some(([url]) => url.includes(file))
    vi.stubGlobal('fetch', fetched)
    render(<PublicSafetyPage />)

    await vi.waitFor(() => expect(asked('stats.json')).toBe(true))
    expect(asked('activity.json')).toBe(false)

    arrive()
    await vi.waitFor(() => expect(asked('activity.json')).toBe(true))
  })
})

describe('a link into the elections page', () => {
  it('scrolls to its target again once the data is above it', async () => {
    window.history.replaceState(null, '', '/elections#decided-heading')
    // jsdom has no scrollIntoView to spy on.
    Element.prototype.scrollIntoView ??= () => {}
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
    failOnly('nothing')
    render(<ElectionsScreen />)
    const early = scroll.mock.calls.length

    await screen.findByRole('combobox', { name: 'Result' })
    expect(scroll.mock.calls.length).toBeGreaterThan(early)
  })
})

describe('the property search while loading', () => {
  it('takes the small loader, so its box is no taller than the input', () => {
    hold()
    render(<PropertiesView />)

    const box = section('Find a Property').querySelector('[aria-busy="true"]')!
    expect(box).toHaveClass('min-h-8')
    expect(box.querySelector('svg')).toHaveAttribute('width', '28')
  })
})

describe('the built page before the query is read', () => {
  it('holds the parcel eyebrow without an ID', () => {
    const { container } = render(<ParcelLoading states={[]} />)

    expect(container.querySelector('.eyebrow')?.textContent).toBe('\u00a0')
  })

  it('shows the incident filters, disabled', () => {
    render(<IncidentsFiltersFallback />)

    expect(screen.getByPlaceholderText('Incident type…')).toBeDisabled()
    expect(screen.getByPlaceholderText('Officer…')).toBeDisabled()
  })
})
