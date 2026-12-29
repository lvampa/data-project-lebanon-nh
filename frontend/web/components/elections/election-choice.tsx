'use client'
import { useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { useHideOnScroll } from '@project/ui/components/site/use-hide-on-scroll'
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@project/ui/components/ui/sheet'
import { useCloseAtDesktop } from '@project/ui/lib/use-close-at-desktop'
import { cn } from '@project/ui/lib/utils'
import { ElectionPicker } from '@/components/elections/election-picker'
import type { DataState } from '@/components/use-data-file'
import { currentLabel } from '@/lib/elections/turnout'
import type { Election, ElectionsFile } from '@/lib/elections/types'

interface Props {
  view: DataState<{ data: ElectionsFile; selected: Election; selectedId: string }>
  onSelect: (id: string) => void
}

// The page's one election picker: a column beside the page on wide screens, and below that a
// strip under the site header which opens it in a sheet. Both keep their size while the file
// loads, so nothing moves when it arrives.
export function ElectionChoice({ view, onSelect }: Props) {
  const [open, setOpen] = useState(false)
  // The strip leaves and returns with the site header, which follows the same rule.
  const hidden = useHideOnScroll()
  useCloseAtDesktop(open, () => setOpen(false), '(min-width: 1024px)')
  const shown = view.status === 'ready' ? view.data : null
  const picker = shown && {
    elections: shown.data.elections,
    selectedId: shown.selectedId,
    onSelect,
  }

  return (
    <>
      <Sheet open={open} onOpenChange={setOpen}>
        {/* The hidden offsets are the header's height plus the strip's own. */}
        <div
          className={cn(
            'sticky top-16 z-30 -mx-5 -mt-6 flex h-15 items-center border-b border-border bg-border px-5 md:top-19 md:-mx-8 md:px-8 lg:hidden',
            'motion-safe:transition-transform motion-safe:duration-300',
            hidden ? '-translate-y-31 md:-translate-y-34' : 'translate-y-0',
          )}
        >
          <SheetTrigger
            disabled={!shown}
            className="group flex h-11 w-full items-center justify-between gap-1.5 rounded-lg border border-input bg-background px-2.5 text-sm font-semibold outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <span className="truncate">
              <span className="sr-only">Election: </span>
              {shown && currentLabel(shown.selected)}
            </span>
            <ChevronDown
              aria-hidden
              className="size-4 shrink-0 text-muted-foreground transition-transform group-data-popup-open:rotate-180 motion-reduce:transition-none"
            />
          </SheetTrigger>
        </div>
        <SheetContent side="top" slide="full" className="max-h-5/6 gap-0 overflow-y-auto lg:hidden">
          <SheetTitle className="p-4">Pick an Election</SheetTitle>
          <div className="px-4 pb-4">
            {picker && <ElectionPicker {...picker} onElectionClick={() => setOpen(false)} />}
          </div>
        </SheetContent>
      </Sheet>

      {/* It sticks at the top of the window and pads itself clear of the header, so it stays
          put whether the header is showing or not. */}
      <aside
        aria-label="Election"
        className="sticky top-0 -mt-23 hidden max-h-dvh w-60 shrink-0 self-start overflow-y-auto pt-23 pb-4 lg:block"
      >
        {picker && <ElectionPicker {...picker} stacked />}
      </aside>
    </>
  )
}
