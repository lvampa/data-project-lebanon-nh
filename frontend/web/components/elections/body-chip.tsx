import { Badge } from '@project/ui/components/ui/badge'
import { BODY_LABEL } from '@/lib/elections/questions'
import type { Question } from '@/lib/elections/types'

// Who put the question on the ballot. Nothing shows while that is not on record.
export function BodyChip({ body }: { body: Question['body'] }) {
  return body ? <Badge variant="secondary">{BODY_LABEL[body]}</Badge> : null
}
