import { useState } from 'react'

// One page of the rows. A new `filterKey` goes back to the first page.
export function usePagedRows<T>(rows: T[], filterKey: string, pageSize: number) {
  const [paged, setPaged] = useState({ filterKey, page: 1 })
  const page = paged.filterKey === filterKey ? paged.page : 1
  return {
    page,
    totalPages: Math.max(1, Math.ceil(rows.length / pageSize)),
    visible: rows.slice((page - 1) * pageSize, page * pageSize),
    setPage: (next: number) => setPaged({ filterKey, page: next }),
  }
}
