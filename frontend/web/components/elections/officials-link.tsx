import Link from 'next/link'

// Under the race results, for a reader who wants to know who holds these seats today.
export function OfficialsLink() {
  return (
    <Link
      href="/government/officials"
      className="w-fit text-sm font-medium text-primary underline underline-offset-4 hover:no-underline"
    >
      Who holds these seats now →
    </Link>
  )
}
