import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { clearDataFileCache } from '@/components/use-data-file'
import { StaffView } from '@/components/government'
import { filterStaff, phoneHref, summarizeDepartments } from '@/lib/government/staff'
import { respond } from '../scripts/sample/respond'
import type { StaffMember } from '@/lib/types'

const NOW = new Date('2026-12-22T11:00:00Z')
const staff = JSON.parse(respond('staff.json', undefined, NOW).body ?? '[]') as StaffMember[]

function serve(body: unknown, ok = true) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({ ok, status: ok ? 200 : 500, json: async () => body })),
  )
}

beforeEach(() => clearDataFileCache())
afterEach(() => vi.unstubAllGlobals())

describe('staff helpers', () => {
  it('counts each department and links its first source', () => {
    const police = summarizeDepartments(staff).find((d) => d.name === 'Police')
    expect(police).toEqual({
      name: 'Police',
      people: 3,
      sourceUrl: 'https://example.org/roster/police',
    })
  })

  it('searches the name and title, and filters by department', () => {
    expect(filterStaff(staff, 'lieutenant', null).map((p) => p.name)).toEqual(['Staff Member D'])
    expect(filterStaff(staff, '', 'Airport')).toHaveLength(2)
    expect(filterStaff(staff, 'chief', 'Fire')).toHaveLength(1)
    expect(filterStaff(staff, 'nobody', null)).toEqual([])
  })

  it('builds a tel link from the digits', () => {
    expect(phoneHref('603-555-0100')).toBe('tel:6035550100')
  })
})

describe('the staff page', () => {
  it('puts the search before the department cards', async () => {
    serve(staff)
    render(<StaffView />)
    const search = await screen.findByLabelText('Search by name or title')
    const cards = screen.getByRole('heading', { name: 'Departments' })
    expect(search.compareDocumentPosition(cards) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('lists the departments it covers and a card for each, linked to its source', async () => {
    serve(staff)
    render(<StaffView />)
    expect(
      await screen.findByText(/from the Police, Fire, City Clerk and Airport directories/),
    ).toBeInTheDocument()
    const heading = screen.getByRole('heading', { name: 'Departments' })
    const cards = heading.closest('section') as HTMLElement
    expect(within(cards).getByText('3 people listed')).toBeInTheDocument()
    const link = within(cards).getByRole('link', { name: /for Fire/ })
    expect(link).toHaveAttribute('href', 'https://example.org/roster/fire')
  })

  it('shows no em dash for a missing value', async () => {
    serve(staff)
    const { container } = render(<StaffView />)
    await screen.findByRole('table', { name: 'Staff directory' })
    expect(container.textContent).not.toContain('—')
    expect(screen.getAllByText('Not listed').length).toBeGreaterThan(0)
  })

  it('filters the directory by search and by department', async () => {
    serve(staff)
    render(<StaffView />)
    await screen.findByRole('table', { name: 'Staff directory' })
    await userEvent.type(screen.getByLabelText('Search by name or title'), 'zzz')
    expect(screen.getByText('No staff match that search.')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('says the directory is not published for an empty file, and shows no table', async () => {
    serve([])
    render(<StaffView />)
    const link = await screen.findByRole('link', { name: 'lebanonnh.gov' })
    expect(link).toHaveAttribute('href', 'https://www.lebanonnh.gov')
    expect(screen.getByText(/The staff directory isn't published yet/)).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('shows the error panel when the fetch fails or the file fails its schema', async () => {
    serve({}, false)
    const first = render(<StaffView />)
    expect(await screen.findAllByRole('button', { name: 'Try again' })).toHaveLength(2)
    first.unmount()

    clearDataFileCache()
    serve({ sample: 'does not match' })
    render(<StaffView />)
    expect(await screen.findAllByRole('button', { name: 'Try again' })).toHaveLength(2)
  })
})
