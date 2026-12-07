import { Badge } from '@project/ui/components/ui/badge'

// Marks text an AI wrote, and that nobody verified. AI text is never shown without this.
export function AiChip({ what }: { what: 'title' | 'summary' }) {
  return <Badge variant="outline">AI {what}, unverified</Badge>
}
