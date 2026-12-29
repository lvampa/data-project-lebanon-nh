'use client'
import { Badge } from '@project/ui/components/ui/badge'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { cn } from '@project/ui/lib/utils'
import { ElectionSource } from '@/components/elections/election-source'
import { RAMP, cityTotals, electionName, rampColor, shading } from '@/lib/elections/turnout'
import type { CountedElection } from '@/lib/elections/types'
import { count, percent } from '@/lib/format'

interface Props {
  election: CountedElection
  hovered: number | null
}

// The headline, the three wards and the city, and the legend for the map's shading.
export function WardTable({ election, hovered }: Props) {
  const { lo, hi, t } = shading(election)
  const city = cityTotals(election)
  return (
    <div className="p-4.5">
      <p className="mb-3.5 text-base">
        <b className="mr-1.5 text-display-3">{percent(city.rate)}</b> turnout of registered voters
        in the {electionName(election)}
        {election.preliminary && (
          <Badge variant="secondary" className="ml-1.5 align-middle">
            Preliminary
          </Badge>
        )}
      </p>
      <Table className="tabular-nums">
        <TableHeader>
          <TableRow>
            <TableHead>Ward</TableHead>
            <TableHead className="text-right">Registered</TableHead>
            <TableHead className="text-right">Ballots</TableHead>
            <TableHead className="text-right">Turnout</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {election.wards.map((ward, i) => (
            <TableRow key={i} data-ward={i + 1} className={cn(hovered === i + 1 && 'bg-accent')}>
              <TableCell>
                <span
                  aria-hidden
                  className="mr-1.5 inline-block size-2.5 rounded-xs"
                  style={{ background: rampColor(t[i]) }}
                />
                Ward {i + 1}
              </TableCell>
              <TableCell className="text-right">{count(ward.checklist)}</TableCell>
              <TableCell className="text-right">{count(ward.ballots)}</TableCell>
              <TableCell className="text-right">{percent(ward.ballots / ward.checklist)}</TableCell>
            </TableRow>
          ))}
          <TableRow className="font-semibold">
            <TableCell>City</TableCell>
            <TableCell className="text-right">{count(city.checklist)}</TableCell>
            <TableCell className="text-right">{count(city.ballots)}</TableCell>
            <TableCell className="text-right">{percent(city.rate)}</TableCell>
          </TableRow>
        </TableBody>
      </Table>
      <div className="mt-3.5 flex items-center gap-2 text-xs text-muted-foreground">
        <span>{percent(Math.max(0, lo)).replace('.0', '')}</span>
        <span
          aria-hidden
          className="h-2.5 flex-1 rounded-xs"
          style={{ background: `linear-gradient(to right, ${RAMP.join(', ')})` }}
        />
        <span>{percent(Math.min(1, hi)).replace('.0', '')}</span>
      </div>
      <div className="mt-3">
        <ElectionSource
          election={election}
          method="The denominator is the names on each ward's checklist."
        />
      </div>
    </div>
  )
}
