import { Badge } from '@project/ui/components/ui/badge'
import { cn } from '@project/ui/lib/utils'

// The two major parties take the first two chart colors, blue and raspberry, as the chart
// legend would. Any other ballot is a plain chip.
const PARTIES: Record<string, { label: string; className: string }> = {
  Democratic: { label: 'Democrat', className: 'bg-chart-1/15 text-chart-1' },
  Republican: { label: 'Republican', className: 'bg-chart-2/15 text-chart-2' },
}

// The party ballot of a primary race.
export function PartyChip({ ballot }: { ballot: string }) {
  const party = PARTIES[ballot]
  return (
    <Badge variant="secondary" className={cn(party?.className)}>
      {party?.label ?? ballot}
    </Badge>
  )
}
