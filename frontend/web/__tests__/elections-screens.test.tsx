import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { clearDataFileCache } from '@/components/use-data-file'
import { ElectionsScreen } from '@/components/elections/elections-screen'
import { OfficialsScreen } from '@/components/elections/officials-screen'
import { PopulationScreen } from '@/components/population/population-screen'
import { respond } from '../scripts/sample/respond'

vi.mock('maplibre-gl', () => ({
  setWorkerUrl: () => {},
  Map: class {
    on() {}
    remove() {}
  },
  Marker: class {},
}))

const NOW = new Date('2026-12-22T11:00:00Z')
const file = (mode?: 'empty') => JSON.parse(respond('elections.json', mode, NOW).body ?? 'null')

function serve(body: unknown, ok = true) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({ ok, status: ok ? 200 : 500, json: async () => body })),
  )
}

beforeEach(() => clearDataFileCache())
afterEach(() => vi.unstubAllGlobals())

describe.each([
  ['elections', ElectionsScreen, 'No election results are published yet.'],
  ['officials', OfficialsScreen, 'No officials are published yet.'],
  ['population', PopulationScreen, 'No population estimates are published yet.'],
])('the %s page', (_name, Screen, emptyText) => {
  it('says so for an empty file', async () => {
    serve(file('empty'))
    render(<Screen />)
    expect(await screen.findByText(emptyText)).toBeInTheDocument()
  })

  it('shows the error panel when the fetch fails or the file fails its schema', async () => {
    serve({}, false)
    const first = render(<Screen />)
    expect((await screen.findAllByRole('alert')).length).toBeGreaterThan(0)
    first.unmount()

    clearDataFileCache()
    serve({ sample: 'does not match' })
    render(<Screen />)
    expect((await screen.findAllByRole('alert')).length).toBeGreaterThan(0)
  })
})

describe('the officials page', () => {
  it('shows the officials in the file', async () => {
    const data = file()
    const real = { ...data.officials, stub: undefined }
    real.officials = [{ ...real.officials[0], holder: 'Holder From The File' }]
    serve({ ...data, officials: real })
    render(<OfficialsScreen />)
    expect(await screen.findAllByText('Holder From The File')).not.toHaveLength(0)
    expect(screen.queryByText('Sample data')).not.toBeInTheDocument()
  })
})

describe('the officials intro', () => {
  it('gives the as-of date and the caveat, and marks the picked ward in words', async () => {
    serve(file())
    render(<OfficialsScreen />)
    expect(
      await screen.findByText(
        /Who holds each elected seat, as of December 5, 2026\. Resignations and appointments since then are not shown\./,
      ),
    ).toBeInTheDocument()
    // The picker's label reads the same as the marker on a seat.
    expect(screen.getAllByText('Your ward')).toHaveLength(1)
    await userEvent.click(screen.getByRole('tab', { name: 'Ward 1' }))
    expect(screen.getAllByText('Your ward').length).toBeGreaterThan(1)
    expect(screen.getAllByText('Every ward').length).toBeGreaterThan(0)
  })
})

describe('the link to the officials page', () => {
  it('sits under the city and the school board races, and goes to Government', async () => {
    serve(file())
    render(<ElectionsScreen />)
    const links = await screen.findAllByRole('link', { name: /Who holds these seats now/ })
    expect(links).toHaveLength(2)
    for (const link of links) expect(link).toHaveAttribute('href', '/government/officials')
  })
})

describe('where the elections figures come from', () => {
  const sheet = { label: 'Sample results sheet', source_url: 'https://example.org/sheet.pdf' }

  it('links each election sheet from the file, on the ward table and each card', async () => {
    const data = file()
    const elections = data.elections.map((e: object) => ({
      ...e,
      sources: [{ ...sheet, fetched_at: '2026-12-04T03:05:13' }],
    }))
    serve({ ...data, elections })
    render(<ElectionsScreen />)
    // The latest March city election has races, so there are cards under the ward table.
    const links = await screen.findAllByRole('link', { name: 'Sample results sheet' })
    expect(links.length).toBeGreaterThan(1)
    for (const link of links) expect(link).toHaveAttribute('href', sheet.source_url)
  })

  it("links the clerk's results page when an election has no sheet on file", async () => {
    serve(file())
    render(<ElectionsScreen />)
    const links = await screen.findAllByRole('link', { name: /City Clerk/ })
    for (const link of links) {
      expect(link).toHaveAttribute('href', 'https://www.lebanonnh.gov/592/Election-Results')
    }
    expect(screen.getAllByText('About these numbers')).toHaveLength(2)
  })
})

describe('ballot questions with no wording or threshold', () => {
  it('filters to the ones with no result shown, and writes headings and dates out', async () => {
    serve(file())
    render(<ElectionsScreen />)
    // The heading is there while loading, so wait for a filter before reading the section.
    const list = (await screen.findByRole('combobox', { name: 'Result' })).closest(
      'section',
    ) as HTMLElement
    expect(list).toHaveTextContent(/\d+ of \d+ questions have no result shown\./)
    await userEvent.click(within(list).getByRole('combobox', { name: 'Result' }))
    await userEvent.click(await screen.findByRole('option', { name: 'Result not shown' }))
    const table = within(list).getByRole('table')
    expect(within(table).queryByText('Passed')).not.toBeInTheDocument()
    expect(within(table).queryByText('Failed')).not.toBeInTheDocument()
    // The sheets print headings in capitals, such as ARTICLE 2. The table writes them out.
    const names = within(table)
      .getAllByRole('link', { name: /^Details of / })
      .map((link) => link.textContent ?? '')
    expect(names.length).toBeGreaterThan(0)
    expect(names.filter((name) => /^[A-Z]{3,} \d/.test(name))).toEqual([])
    expect(table.textContent).not.toMatch(/\d{4}-\d{2}-\d{2}/)
    expect(within(table).getAllByRole('columnheader').at(-1)).toContainElement(
      within(table).getByRole('combobox', { name: 'Year' }),
    )
  })
})
