import { CLERK_RESULTS } from '@/lib/elections/clerk'

// The one line for a question whose wording is not on file.
export function MissingWording() {
  return (
    <p className="max-w-prose text-sm text-muted-foreground">
      Wording not added yet. It is on the sample ballot.{' '}
      <a
        href={CLERK_RESULTS.href}
        className="font-medium text-primary underline underline-offset-4 hover:no-underline"
      >
        City Clerk&apos;s election page
      </a>
    </p>
  )
}
