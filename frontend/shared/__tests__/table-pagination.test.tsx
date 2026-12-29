import '@testing-library/jest-dom/vitest'
import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { TablePagination } from '@project/ui/components/data/table-pagination'

const props = {
  total: 750,
  noun: 'results',
  totalPages: 38,
  pageSize: 20,
  pageSizes: [20, 50],
  onPageSizeChange: () => {},
}

describe('the table pagination', () => {
  it('says the total and the page, and grays out a button with no page to go to', () => {
    render(<TablePagination {...props} page={1} onPageChange={() => {}} />)

    expect(screen.getByText(/· Page 1 of 38/)).toHaveTextContent('750 results')
    expect(screen.getByRole('button', { name: /Previous/ })).toBeDisabled()
    expect(screen.getByRole('button', { name: /Next/ })).toBeEnabled()
  })

  it('goes to the next page and changes the rows per page', async () => {
    const user = userEvent.setup()
    const onPageChange = vi.fn()
    const onPageSizeChange = vi.fn()
    render(
      <TablePagination
        {...props}
        page={38}
        onPageChange={onPageChange}
        onPageSizeChange={onPageSizeChange}
      />,
    )

    expect(screen.getByRole('button', { name: /Next/ })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: /Previous/ }))
    expect(onPageChange).toHaveBeenCalledWith(37)
    await user.click(screen.getByRole('combobox', { name: 'Rows per page' }))
    await user.click(await screen.findByRole('option', { name: '50' }))
    expect(onPageSizeChange).toHaveBeenCalledWith(50)
  })
})
