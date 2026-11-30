import '@testing-library/jest-dom/vitest'
import { describe, it, expect, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { DataTable } from '@project/ui/components/data/data-table'

const columns = [
  { id: 'name', header: 'Name', sortable: true },
  { id: 'count', header: 'Count', numeric: true },
]
const rows = [
  { name: 'Beta', count: 2 },
  { name: 'Alpha', count: 1 },
]

function firstCells() {
  return screen
    .getAllByRole('row')
    .slice(1)
    .map((row) => within(row).getAllByRole('cell')[0].textContent)
}

describe('DataTable sorting', () => {
  it('sorts from the keyboard and updates aria-sort', async () => {
    const user = userEvent.setup()
    render(<DataTable columns={columns} rows={rows} />)
    const header = screen.getByRole('columnheader', { name: /name/i })
    expect(header).toHaveAttribute('aria-sort', 'none')

    await user.tab()
    expect(within(header).getByRole('button')).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(header).toHaveAttribute('aria-sort', 'ascending')
    expect(firstCells()).toEqual(['Alpha', 'Beta'])

    await user.keyboard('{Enter}')
    expect(header).toHaveAttribute('aria-sort', 'descending')
    expect(firstCells()).toEqual(['Beta', 'Alpha'])

    await user.keyboard('{Enter}')
    expect(header).toHaveAttribute('aria-sort', 'none')
  })

  it('gives a column that is not sortable no button and no aria-sort', () => {
    render(<DataTable columns={columns} rows={rows} />)
    const header = screen.getByRole('columnheader', { name: 'Count' })
    expect(within(header).queryByRole('button')).toBeNull()
    expect(header).not.toHaveAttribute('aria-sort')
  })
})

describe('DataTable rows', () => {
  it('lets the keyboard open a row with Enter or Space', async () => {
    const user = userEvent.setup()
    const onRowClick = vi.fn()
    render(<DataTable columns={columns} rows={rows} onRowClick={onRowClick} />)

    await user.tab() // the sortable Name header
    await user.tab()
    expect(screen.getAllByRole('row')[1]).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(onRowClick).toHaveBeenLastCalledWith(rows[0])

    await user.keyboard(' ')
    expect(onRowClick).toHaveBeenCalledTimes(2)
  })

  it('opens a row on click, and is not focusable without onRowClick', () => {
    const onRowClick = vi.fn()
    const { unmount } = render(<DataTable columns={columns} rows={rows} onRowClick={onRowClick} />)
    fireEvent.click(screen.getAllByRole('row')[2])
    expect(onRowClick).toHaveBeenCalledWith(rows[1])
    unmount()

    render(<DataTable columns={columns} rows={rows} />)
    expect(screen.getAllByRole('row')[1]).not.toHaveAttribute('tabindex')
  })

  it('ignores a key pressed inside a control in the row', () => {
    const onRowClick = vi.fn()
    render(
      <DataTable
        columns={[{ id: 'name', header: 'Name', accessor: () => <button>Inner</button> }]}
        rows={rows}
        onRowClick={onRowClick}
      />,
    )
    fireEvent.keyDown(screen.getAllByRole('button', { name: 'Inner' })[0], { key: 'Enter' })
    expect(onRowClick).not.toHaveBeenCalled()
  })
})
