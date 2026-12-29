import { Check, X } from 'lucide-react'
import { Badge } from '@project/ui/components/ui/badge'

// Passed or failed, always with an icon and a word. Solid and outline, not green and red, so
// a result reads as a fact and not as good or bad news. Nothing shows while the share needed
// to pass is not on record.
export function ResultChip({ passed }: { passed: boolean | null }) {
  if (passed === null) return null
  const Icon = passed ? Check : X
  return (
    <Badge variant={passed ? 'default' : 'outline'}>
      <Icon aria-hidden />
      {passed ? 'Passed' : 'Failed'}
    </Badge>
  )
}
