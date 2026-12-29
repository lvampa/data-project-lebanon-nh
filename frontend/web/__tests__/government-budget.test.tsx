import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { budgetsFileSchema } from '@project/ui/lib/schemas'
import { clearDataFileCache } from '@/components/use-data-file'
import { BudgetView } from '@/components/government'
import {
  biggestChanges,
  departmentsFor,
  displayName,
  topBars,
  totalFor,
} from '@/lib/government/budget'
import { respond } from '../scripts/sample/respond'

const NOW = new Date('2026-12-22T11:00:00Z')
const budgets = budgetsFileSchema.parse(
  JSON.parse(respond('budgets.json', undefined, NOW).body ?? 'null'),
)
const spending = departmentsFor(budgets, '1100', 'spending')

function serve(body: unknown, ok = true) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({ ok, status: ok ? 200 : 500, json: async () => body })),
  )
}

async function renderPage(body: unknown = budgets) {
  serve(body)
  const view = render(<BudgetView />)
  await vi.waitFor(() => expect(screen.queryByRole('status')).not.toBeInTheDocument())
  return view
}

const table = () => screen.getByRole('table', { name: 'Budget by department' })
const row = (name: string) => within(table()).getByRole('row', { name: new RegExp(name) })

beforeEach(() => clearDataFileCache())
afterEach(() => vi.unstubAllGlobals())

describe('budget helpers', () => {
  it('keeps revenue out of a spending total', () => {
    expect(spending.every((d) => d.kind === 'spending')).toBe(true)
    expect(totalFor(spending, 2026)).toBe(35045250.75)
  })

  it('has no total for a year that is not parsed', () => {
    expect(totalFor(spending, 2023)).toBeNull()
  })

  it('folds departments past the top ten into one row', () => {
    const bars = topBars(spending, 2026)
    expect(bars).toHaveLength(11)
    expect(bars.at(-1)).toEqual({ name: 'Other departments', amount: 175000 })
  })

  it('ranks changes by dollars', () => {
    const { up, down } = biggestChanges(spending, 2025, 2026)
    expect(up.map((m) => m.name)).toEqual(['Police', 'Fire', 'Public Works'])
    expect(down.map((m) => m.name)).toEqual(['Old Sample Program'])
  })

  it('title-cases a heading printed in capitals', () => {
    const department = { ...spending[0], name: 'PLANNING AND DEVELOPMENT' }
    expect(displayName(department)).toBe('Planning and Development')
  })
})

describe('the budget page', () => {
  it('shows the General Fund spending total and its change from the amended year', async () => {
    await renderPage()
    const hero = screen.getByRole('group', { name: 'General Fund spending, 2026 approved' })
    expect(within(hero).getByText('$35,045,251')).toBeInTheDocument()
    expect(hero).toHaveTextContent(/\+\$[\d,]+ \(\+[\d.]+%\) from 2025 \(amended\)/)
    expect(within(hero).getByRole('link', { name: /Line Item Budget/ })).toBeInTheDocument()
  })

  it('says a year is not added, and marks a new department and one cut to zero', async () => {
    await renderPage()
    expect(row('City Clerk')).toHaveTextContent('Not added yet')
    expect(row('City Clerk')).toHaveTextContent('+$20,000 (+2.5%)')
    expect(row('Sample Resilience Office')).toHaveTextContent('New')
    expect(row('Old Sample Program')).toHaveTextContent('$0')
  })

  it('links the source PDF', async () => {
    await renderPage()
    const links = screen.getAllByRole('link', { name: /2026 Line Item Budget/ })
    // Once with the total, and once with the method under the table.
    expect(links).toHaveLength(2)
    for (const link of links) {
      expect(link).toHaveAttribute('href', 'https://example.org/sample-2026-line-items.pdf')
    }
  })

  it('switches between revenue and spending, and between funds', async () => {
    await renderPage()
    await userEvent.click(screen.getByRole('tab', { name: 'Revenue' }))
    expect(row('Property Taxes')).toHaveTextContent('$43,500,000')
    expect(within(table()).queryByText('Police')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: 'Water Fund' }))
    expect(screen.getByText('This fund has no revenue lines in the budget.')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('says no figures are published for a file with no departments', async () => {
    await renderPage({ ...budgets, departments: [] })
    expect(screen.getByText('No budget figures are published yet.')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('shows the loading state until the file arrives', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise(() => {})),
    )
    render(<BudgetView />)
    expect(screen.getAllByRole('status')).toHaveLength(1)
  })

  it('shows the error panel when the fetch fails or the file fails its schema', async () => {
    serve({}, false)
    const first = render(<BudgetView />)
    expect(await screen.findAllByRole('button', { name: 'Try again' })).toHaveLength(2)
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    first.unmount()

    clearDataFileCache()
    serve({ sample: 'does not match' })
    render(<BudgetView />)
    expect(await screen.findAllByRole('button', { name: 'Try again' })).toHaveLength(2)
  })
})
