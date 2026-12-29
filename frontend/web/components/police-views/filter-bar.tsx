'use client'
import { useState } from 'react'
import { useCloseAtDesktop } from '@project/ui/lib/use-close-at-desktop'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@project/ui/components/ui/select'
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@project/ui/components/ui/sheet'
import { Tabs } from '@project/ui/components/ui/tabs'
import { categoryOf } from '@/lib/police-map/categories'
import {
  DEFAULT_FILTERS,
  KINDS,
  RANGES,
  TIMES,
  isDefault,
  sheetFilterCount,
  type Filters,
} from '@/lib/police-views/filters'

interface Props {
  filters: Filters
  onChange: (filters: Filters) => void
  // The count line, such as "1,204 of 19,316 log entries", or null while loading.
  count: string | null
  // Places has one fixed lens, so it shows what it counts instead of the kind chips.
  lens: string | null
  // Roads count every entry or only traffic, so it shows that switch instead of the kind chips.
  roadsKind?: boolean
  // On the Officers tab every officer shows, so the officer filter steps aside.
  showOfficer: boolean
}

const CHIP =
  'inline-flex h-9 shrink-0 items-center gap-2 whitespace-nowrap rounded-full border border-input bg-card px-3.5 text-sm font-medium hover:border-ring aria-pressed:border-primary aria-pressed:bg-primary aria-pressed:text-primary-foreground'
export function FilterBar({ filters, onChange, count, lens, roadsKind, showOfficer }: Props) {
  const [sheetOpen, setSheetOpen] = useState(false)
  useCloseAtDesktop(sheetOpen, () => setSheetOpen(false))
  const set = (change: Partial<Filters>) => onChange({ ...filters, ...change })
  const hidden = sheetFilterCount(filters)

  const selects = (
    <>
      <FilterSelect
        label="Time of day"
        options={TIMES}
        value={filters.time}
        onChange={(time) => set({ time })}
      />
      <FilterSelect
        label="Dates"
        options={RANGES}
        value={filters.range}
        onChange={(range) => set({ range })}
      />
    </>
  )

  return (
    <div className="mb-3.5 flex flex-wrap items-center gap-x-4 gap-y-2.5">
      {lens ? (
        <p className="text-sm text-muted-foreground">{lens}</p>
      ) : roadsKind ? (
        <Tabs
          variant="pill"
          items={[
            { id: 'all', label: 'All activity' },
            { id: 'traffic', label: 'Traffic' },
          ]}
          value={filters.kind}
          onChange={(id) => set({ kind: id as Filters['kind'] })}
        />
      ) : (
        <div
          role="group"
          aria-label="Kind of activity"
          className="flex min-w-0 flex-1 flex-wrap gap-1.5 md:flex-none"
        >
          {KINDS.map((kind) => (
            <button
              key={kind.id}
              type="button"
              aria-pressed={filters.kind === kind.id}
              onClick={() => set({ kind: kind.id })}
              className={CHIP}
            >
              {kind.category && (
                <span
                  aria-hidden
                  className="size-2 rounded-full ring-2 ring-card"
                  style={{ background: categoryOf(kind.category).color }}
                />
              )}
              {kind.label}
            </button>
          ))}
        </div>
      )}

      <div className="hidden flex-wrap gap-2 md:flex">{selects}</div>

      {showOfficer && filters.officer && (
        <span className="inline-flex h-9 items-center gap-1 rounded-full bg-secondary pl-3.5 pr-1 text-sm font-medium">
          Officer: {filters.officer}
          <button
            type="button"
            aria-label="Show every officer"
            onClick={() => set({ officer: null })}
            className="size-7 rounded-full text-base text-muted-foreground hover:bg-accent hover:text-foreground"
          >
            ×
          </button>
        </span>
      )}

      <FilterSheet
        open={sheetOpen}
        onOpenChange={setSheetOpen}
        trigger={hidden ? `Filters (${hidden})` : 'Filters'}
        onClear={() => onChange({ ...DEFAULT_FILTERS, kind: filters.kind })}
      >
        {selects}
      </FilterSheet>

      <div className="flex w-full items-center gap-3 text-sm text-muted-foreground md:ml-auto md:w-auto">
        {count && <span className="tabular-nums">{count}</span>}
        {!isDefault(filters) && (
          <button
            type="button"
            onClick={() => onChange(DEFAULT_FILTERS)}
            className="font-medium text-primary hover:underline"
          >
            Clear filters
          </button>
        )}
      </div>
    </div>
  )
}

// One of the bar's drop-downs, at the height of the chips beside it.
function FilterSelect<Id extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: readonly { id: Id; label: string }[]
  value: Id
  onChange: (value: Id) => void
}) {
  const items = options.map((option) => ({ value: option.id, label: option.label }))
  return (
    <Select items={items} value={value} onValueChange={(next) => next && onChange(next as Id)}>
      {/* The sheet shows below md and the row from md up, so the width picks the size. */}
      <SelectTrigger
        aria-label={label}
        className="w-full bg-card text-base data-[size=default]:h-11 md:w-fit md:text-sm md:data-[size=default]:h-9"
      >
        <SelectValue />
      </SelectTrigger>
      <SelectContent
        alignItemWithTrigger={false}
        align="start"
        className="w-auto min-w-(--anchor-width)"
      >
        {items.map((item) => (
          <SelectItem key={item.value} value={item.value}>
            {item.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

// The filters a phone has no room for, in a sheet from the right. The page shows behind it.
// Its button comes first in the row, so it sits where the chip did.
function FilterSheet({
  open,
  onOpenChange,
  trigger,
  onClear,
  children,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  trigger: string
  onClear: () => void
  children: React.ReactNode
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetTrigger className={`${CHIP} md:hidden`}>{trigger}</SheetTrigger>
      <SheetContent
        side="right"
        className="gap-3.5 bg-background px-4 pb-safe pt-5 data-[side=right]:w-5/6 md:hidden"
      >
        <SheetTitle className="text-display-3">Filters</SheetTitle>
        {children}
        <div className="mt-auto grid grid-cols-[1fr_2fr] gap-2.5">
          <button
            type="button"
            onClick={onClear}
            className="h-12 rounded-full border border-input bg-card font-semibold"
          >
            Clear
          </button>
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            className="h-12 rounded-full bg-primary font-semibold text-primary-foreground"
          >
            Apply
          </button>
        </div>
      </SheetContent>
    </Sheet>
  )
}
