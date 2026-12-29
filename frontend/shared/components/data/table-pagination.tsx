'use client'
import { useId } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '../ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select'

// The footer of a paged table, as shadcn's data table lays it out: the page on the left, and the
// rows per page and the page buttons on the right. A button with no page to go to is disabled,
// not hidden, so the others stay put.
export function TablePagination({
  total,
  noun,
  page,
  totalPages,
  onPageChange,
  pageSize,
  pageSizes,
  onPageSizeChange,
}: {
  // How many rows match, across every page, and what to call them, such as "results".
  total: number
  noun: string
  page: number
  totalPages: number
  onPageChange: (page: number) => void
  pageSize: number
  pageSizes: number[]
  onPageSizeChange: (size: number) => void
}) {
  const label = useId()
  const sizes = pageSizes.map((size) => ({ value: String(size), label: String(size) }))
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
      <p className="text-muted-foreground">
        <span className="font-medium text-foreground">{total.toLocaleString('en-US')}</span> {noun}{' '}
        · Page {page} of {totalPages}
      </p>
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-2">
          <span id={label} className="text-muted-foreground">
            Rows per page
          </span>
          <Select
            items={sizes}
            value={String(pageSize)}
            onValueChange={(next) => next && onPageSizeChange(Number(next))}
          >
            <SelectTrigger size="sm" aria-labelledby={label}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {sizes.map((size) => (
                <SelectItem key={size.value} value={size.value}>
                  {size.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <Button
          variant="outline"
          size="sm"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          <ChevronLeft data-icon="inline-start" />
          Previous
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
        >
          Next
          <ChevronRight data-icon="inline-end" />
        </Button>
      </div>
    </div>
  )
}
