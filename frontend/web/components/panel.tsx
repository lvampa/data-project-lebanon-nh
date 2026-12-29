import type { HTMLAttributes } from 'react'
import { cn } from '@project/ui/lib/utils'

// The bordered card a figure, table or list sits in. The caller sets the padding and layout.
export function Panel({
  as: Element = 'div',
  className,
  ...props
}: HTMLAttributes<HTMLElement> & { as?: 'div' | 'article' | 'section' | 'ul' | 'li' }) {
  return (
    <Element
      className={cn('rounded-xl border border-border bg-card shadow-md', className)}
      {...props}
    />
  )
}
