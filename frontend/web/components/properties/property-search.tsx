'use client'
import { useState } from 'react'
import Link from 'next/link'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { Input } from '@project/ui/components/ui/input'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { parcelHref, searchByAddress, typeLabel } from '@/lib/properties/format'
import type { PropertyIndexRow } from '@/lib/properties/types'
import { dollars, count } from '@/lib/format'

const SHOWN = 25

// Search by address only. Owners are not searched.
export function PropertySearch({ rows }: { rows: PropertyIndexRow[] }) {
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const [query, setQuery] = useState(searchParams.get('q') ?? '')
  // The text stays in the address, so a search can be shared and the back button returns to it.
  const updateQuery = (value: string) => {
    setQuery(value)
    const params = new URLSearchParams(searchParams.toString())
    if (value) params.set('q', value)
    else params.delete('q')
    const search = params.toString()
    router.replace(search ? `${pathname}?${search}` : pathname, { scroll: false })
  }
  const found = searchByAddress(rows, query)
  const searched = query.trim() !== ''

  return (
    <div className="flex flex-col gap-3">
      <Input
        type="search"
        aria-label="Search by address"
        placeholder="Search by address"
        value={query}
        className="max-w-sm"
        onChange={(event) => updateQuery(event.target.value)}
      />
      {searched && found.length === 0 && (
        <p role="status" className="text-sm">
          No property matches that address. Try the street name alone.
        </p>
      )}
      {found.length > 0 && (
        <>
          <p role="status" className="text-sm text-muted-foreground">
            {found.length > SHOWN
              ? `Showing ${SHOWN} of ${count(found.length)} properties. Add more of the address to narrow it.`
              : `${found.length} ${found.length === 1 ? 'property' : 'properties'}`}
          </p>
          <Table className="tabular-nums">
            <TableHeader>
              <TableRow>
                <TableHead>Address</TableHead>
                <TableHead>Type</TableHead>
                <TableHead className="text-right">Assessed</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {found.slice(0, SHOWN).map((row) => (
                <TableRow key={row.mblu}>
                  <TableCell>
                    <Link
                      href={parcelHref(row.mblu)}
                      className="font-medium text-primary underline underline-offset-4 hover:no-underline"
                    >
                      {row.location}
                    </Link>
                  </TableCell>
                  <TableCell>{typeLabel(row.land_use)}</TableCell>
                  <TableCell className="text-right">
                    {row.assessed === null ? null : dollars(row.assessed)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </>
      )}
    </div>
  )
}
