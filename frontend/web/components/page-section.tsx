import type { ReactNode } from 'react'
import { cn } from '@project/ui/lib/utils'

// One section of a page: a heading that names the region, an optional line under it, and the body.
export function PageSection({
  id,
  title,
  sub,
  note,
  badge,
  actions,
  anchored,
  prose,
  className,
  children,
}: {
  // The heading's id, which a link into the page scrolls to.
  id: string
  title: string
  sub?: ReactNode
  // A second paragraph under the first.
  note?: ReactNode
  badge?: ReactNode
  // Controls at the end of the heading's row.
  actions?: ReactNode
  // Leaves room for the sticky header when a link scrolls to the heading.
  anchored?: boolean
  // Keeps the line under the heading to a readable width.
  prose?: boolean
  className?: string
  children: ReactNode
}) {
  const heading = (
    <h2 id={id} className={cn('text-display-3', anchored && 'scroll-mt-24')}>
      {title}
    </h2>
  )
  const line = cn('mt-1 text-sm text-muted-foreground', prose && 'max-w-prose')
  const titled =
    sub || note || badge || actions ? (
      <div>
        {badge ? (
          <div className="flex flex-wrap items-center gap-2.5">
            {heading}
            {badge}
          </div>
        ) : (
          heading
        )}
        {sub && <p className={line}>{sub}</p>}
        {note && <p className={line}>{note}</p>}
      </div>
    ) : (
      heading
    )
  return (
    <section aria-labelledby={id} className={cn('flex flex-col gap-4', className)}>
      {actions ? (
        <div className="flex flex-wrap items-end justify-between gap-2.5">
          {titled}
          {actions}
        </div>
      ) : (
        titled
      )}
      {children}
    </section>
  )
}
