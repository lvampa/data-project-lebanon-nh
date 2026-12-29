import { Badge } from '@project/ui/components/ui/badge'

// Marks a ballot question's AI summary as unverified. The summary is never shown without this.
export function AiChip() {
  return <Badge variant="outline">AI summary, unverified</Badge>
}
