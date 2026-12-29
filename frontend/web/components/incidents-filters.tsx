'use client'
import { useRouter, useSearchParams, usePathname } from 'next/navigation'
import { useCallback } from 'react'
import { Input } from '@project/ui/components/ui/input'
import { Button } from '@project/ui/components/ui/button'

const ROW = 'flex gap-2 mb-4 flex-wrap'
const TYPE = { placeholder: 'Incident type…', className: 'w-48' }
const OFFICER = { placeholder: 'Officer…', className: 'w-36' }

// What stands in the built page until the query can be read. It is the filters' own row,
// so it wraps where they do.
export function IncidentsFiltersFallback() {
  return (
    <div className={ROW}>
      <Input {...TYPE} disabled />
      <Input {...OFFICER} disabled />
    </div>
  )
}

export function IncidentsFilters() {
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()

  const updateFilter = useCallback(
    (key: string, value: string) => {
      const params = new URLSearchParams(searchParams.toString())
      if (value) {
        params.set(key, value)
      } else {
        params.delete(key)
      }
      router.replace(`${pathname}?${params.toString()}`)
    },
    [router, pathname, searchParams],
  )

  const hasFilters = searchParams.has('incident_type') || searchParams.has('officer')

  return (
    <div className={ROW}>
      <Input
        {...TYPE}
        defaultValue={searchParams.get('incident_type') ?? ''}
        onBlur={(e) => updateFilter('incident_type', e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') updateFilter('incident_type', (e.target as HTMLInputElement).value)
        }}
      />
      <Input
        {...OFFICER}
        defaultValue={searchParams.get('officer') ?? ''}
        onBlur={(e) => updateFilter('officer', e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') updateFilter('officer', (e.target as HTMLInputElement).value)
        }}
      />
      {hasFilters && (
        <Button variant="ghost" onClick={() => router.replace(pathname)}>
          Clear
        </Button>
      )}
    </div>
  )
}
