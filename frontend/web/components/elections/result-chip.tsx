import { Check, X } from 'lucide-react'

// Passed or failed, always with an icon and a word. Nothing shows while the share needed to pass
// is not on record.
export function ResultChip({ passed }: { passed: boolean | null }) {
  if (passed === null) return null
  const Icon = passed ? Check : X
  return (
    <span className="inline-flex shrink-0 items-center gap-1 text-sm font-semibold">
      <Icon aria-hidden className="size-4" />
      {passed ? 'Passed' : 'Failed'}
    </span>
  )
}
