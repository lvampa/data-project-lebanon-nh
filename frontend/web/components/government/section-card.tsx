import Link from 'next/link'
import { Card, CardContent, CardTitle } from '@project/ui/components/ui/card'
import type { SectionFact } from '@/lib/government/facts'
import type { GovernmentSection } from '@/lib/government/sections'

// The title's link covers the whole card. The source link sits above it, so it can be picked.
export function SectionCard({
  section,
  fact,
}: {
  section: GovernmentSection
  fact?: SectionFact | null
}) {
  const Icon = section.icon
  return (
    <Card className="relative h-full shadow-md transition-colors hover:bg-accent has-[a:focus-visible]:ring-3 has-[a:focus-visible]:ring-ring/50">
      {/* Not CardHeader: its container query can trap the link's overlay inside the header. */}
      <div className="px-4">
        <CardTitle className="flex items-center gap-2.5 text-xl font-semibold">
          <Icon aria-hidden className="size-6 shrink-0 text-primary" strokeWidth={1.5} />
          <Link
            href={section.href}
            className="after:absolute after:inset-0 focus-visible:outline-none"
          >
            {section.title}
          </Link>
        </CardTitle>
      </div>
      <CardContent className="flex flex-1 flex-col gap-1">
        {fact ? (
          <>
            <p className="text-display-3 tabular-nums">{fact.headline}</p>
            <p className="text-muted-foreground">{fact.detail}</p>
            <p className="mt-auto pt-2 text-xs text-muted-foreground">
              Source:{' '}
              <a
                href={fact.source.href}
                className="relative underline underline-offset-4 hover:no-underline"
              >
                {fact.source.name}
              </a>
            </p>
          </>
        ) : (
          <p className="text-muted-foreground">{section.description}</p>
        )}
      </CardContent>
    </Card>
  )
}
