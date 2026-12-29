import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { FilterBar } from '@/components/police-views/filter-bar'
import { DEFAULT_FILTERS } from '@/lib/police-views/filters'

function bar(props: Partial<React.ComponentProps<typeof FilterBar>> = {}) {
  const onChange = vi.fn()
  render(
    <FilterBar
      filters={{ ...DEFAULT_FILTERS, time: 'night' }}
      onChange={onChange}
      count="12 of 40 incidents"
      lens={null}
      showOfficer={false}
      {...props}
    />,
  )
  return onChange
}

describe('the phone filter sheet', () => {
  it('opens a dialog named Filters from the Filters button, with the title and the selects', async () => {
    const user = userEvent.setup()
    bar()
    expect(screen.queryByRole('dialog')).toBeNull()

    await user.click(screen.getByRole('button', { name: 'Filters (1)' }))

    const dialog = await screen.findByRole('dialog', { name: 'Filters' })
    expect(dialog).toHaveTextContent('Filters')
    expect(within(dialog).getByRole('combobox', { name: 'Dates' })).toHaveTextContent(
      'Last 12 months',
    )
    expect(screen.getByRole('button', { name: 'Apply' })).toBeInTheDocument()
  })

  it('takes a choice from a drop-down and stays open', async () => {
    const user = userEvent.setup()
    const onChange = bar()
    await user.click(screen.getByRole('button', { name: 'Filters (1)' }))
    const dialog = await screen.findByRole('dialog', { name: 'Filters' })

    await user.click(within(dialog).getByRole('combobox', { name: 'Dates' }))
    await user.click(await screen.findByRole('option', { name: 'Last 30 days' }))

    expect(onChange).toHaveBeenCalledWith({ ...DEFAULT_FILTERS, time: 'night', range: '30' })
    expect(screen.getByRole('dialog', { name: 'Filters' })).toBeInTheDocument()
  })

  it('closes with Escape and gives focus back to the Filters button', async () => {
    const user = userEvent.setup()
    bar()
    const opener = screen.getByRole('button', { name: 'Filters (1)' })
    await user.click(opener)
    await screen.findByRole('dialog', { name: 'Filters' })

    await user.keyboard('{Escape}')

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(opener).toHaveFocus()
  })

  it('closes with the Apply button', async () => {
    const user = userEvent.setup()
    bar()
    await user.click(screen.getByRole('button', { name: 'Filters (1)' }))
    await screen.findByRole('dialog', { name: 'Filters' })

    await user.click(screen.getByRole('button', { name: 'Apply' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('clears the filters but the kind with Clear, and stays open', async () => {
    const user = userEvent.setup()
    const onChange = bar({ filters: { ...DEFAULT_FILTERS, kind: 'traffic', time: 'night' } })
    await user.click(screen.getByRole('button', { name: 'Filters (1)' }))
    await user.click(await screen.findByRole('button', { name: 'Clear' }))

    expect(onChange).toHaveBeenCalledWith({ ...DEFAULT_FILTERS, kind: 'traffic' })
    expect(screen.getByRole('dialog', { name: 'Filters' })).toBeInTheDocument()
  })
})

describe('the phone filter sheet when the window widens', () => {
  it('closes at the desktop width, so no backdrop or focus trap stays behind', async () => {
    const listeners = new Set<(event: { matches: boolean }) => void>()
    vi.stubGlobal('matchMedia', () => ({
      matches: false,
      addEventListener: (_: string, listener: (event: { matches: boolean }) => void) =>
        listeners.add(listener),
      removeEventListener: (_: string, listener: (event: { matches: boolean }) => void) =>
        listeners.delete(listener),
    }))
    const user = userEvent.setup()
    bar()
    await user.click(screen.getByRole('button', { name: 'Filters (1)' }))
    await screen.findByRole('dialog', { name: 'Filters' })

    act(() => listeners.forEach((listener) => listener({ matches: true })))

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    vi.unstubAllGlobals()
  })
})

describe('the desktop filter row', () => {
  it('takes a choice from a drop-down with the keyboard alone', async () => {
    const user = userEvent.setup()
    const onChange = bar()
    const dates = screen.getByRole('combobox', { name: 'Dates' })
    act(() => dates.focus())

    await user.keyboard('{Enter}')
    await screen.findByRole('listbox')
    // One press at a time, since the highlight moves after a render.
    for (const name of ['Last 90 days', 'Last 30 days']) {
      await user.keyboard('{ArrowDown}')
      await waitFor(() => expect(screen.getByRole('option', { name })).toHaveFocus())
    }
    await user.keyboard('{Enter}')

    expect(onChange).toHaveBeenCalledWith({ ...DEFAULT_FILTERS, time: 'night', range: '30' })
    await waitFor(() => expect(dates).toHaveFocus())
  })
})
