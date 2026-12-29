import { Card, CardContent, CardHeader, CardTitle } from '@project/ui/components/ui/card'
import { boardCounts, type BoardSummary } from '@/lib/government/meetings'
import { longDate } from '@/lib/format'

// How often one board meets: last year's count, this year so far, and the last meeting.
export function BoardCard({ board, today }: { board: BoardSummary; today: string }) {
  const counts = boardCounts(board, today)
  return (
    <Card className="h-full shadow-md">
      <CardHeader>
        <CardTitle>{board.name}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-1 text-sm">
        <p>
          {counts.heldLastFullYear > 0
            ? `${counts.heldLastFullYear} in ${counts.lastFullYear}`
            : `No meetings held in ${counts.lastFullYear}`}
        </p>
        <p>
          {counts.heldThisYear} so far in {counts.thisYear}
        </p>
        <p className="text-muted-foreground">
          {counts.lastHeld ? `Last met ${longDate(counts.lastHeld)}` : 'No meeting on record'}
        </p>
      </CardContent>
    </Card>
  )
}
