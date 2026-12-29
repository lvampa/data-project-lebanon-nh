import type { ReactNode } from 'react'

const linkClass = 'font-medium text-primary underline underline-offset-4 hover:no-underline'

type Source = { name: string; href: string }

// Where a figure comes from, a link to it, and how it was counted. Several sources are listed.
export function SourceNote({ source, method }: { source: Source | Source[]; method?: ReactNode }) {
  const sources = Array.isArray(source) ? source : [source]
  return (
    <p className="max-w-prose text-sm text-muted-foreground">
      Source:{' '}
      {sources.map((item, i) => (
        <span key={`${item.name} ${item.href}`}>
          {i > 0 && ', '}
          <a href={item.href} className={linkClass}>
            {item.name}
          </a>
        </span>
      ))}
      .{method && <> {method}</>}
    </p>
  )
}
