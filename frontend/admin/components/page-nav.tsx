'use client'
import { Suspense } from 'react'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { Button } from '@project/ui/components/ui/button'

interface Props {
  page: number
  total: number
  perPage: number
}

function Pagination({
  page,
  totalPages,
  onPageChange,
}: {
  page: number
  totalPages: number
  onPageChange: (page: number) => void
}) {
  if (totalPages <= 1) return null
  return (
    <div className="flex items-center gap-2 mt-4">
      {page > 1 && (
        <Button variant="outline" size="sm" onClick={() => onPageChange(page - 1)}>
          ← Prev
        </Button>
      )}
      <span className="text-sm text-muted-foreground">
        Page {page} of {totalPages}
      </span>
      {page < totalPages && (
        <Button variant="outline" size="sm" onClick={() => onPageChange(page + 1)}>
          Next →
        </Button>
      )}
    </div>
  )
}

function PageNavInner({ page, total, perPage }: Props) {
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const totalPages = Math.ceil(total / perPage)

  function goTo(next: number) {
    const params = new URLSearchParams(searchParams)
    params.set('page', String(next))
    router.push(`${pathname}?${params}`)
  }

  return <Pagination page={page} totalPages={totalPages} onPageChange={goTo} />
}

// useSearchParams needs a Suspense boundary, so it lives here once instead of in every page.
export function PageNav(props: Props) {
  return (
    <Suspense>
      <PageNavInner {...props} />
    </Suspense>
  )
}
