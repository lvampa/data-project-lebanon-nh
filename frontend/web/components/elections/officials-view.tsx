'use client'
import { useState, useSyncExternalStore, type ReactNode } from 'react'
import Link from 'next/link'
import { AboutTheseNumbers } from '@project/ui/components/site/about-these-numbers'
import { Tabs } from '@project/ui/components/ui/tabs'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { cn } from '@project/ui/lib/utils'
import { Figure } from '@/components/data-status'
import { SampleBadge } from '@/components/sample-badge'
import { raceAnchorFor } from '@/lib/elections/questions'
import { howTheyGotTheSeat, longMonthYear, monthsLeft, wardOf } from '@/lib/elections/officials'
import { longDate } from '@/lib/elections/turnout'
import { CLERK_RESULTS } from '@/lib/elections/clerk'
import type { Election, Official, OfficialsBlock } from '@/lib/elections/types'

const WARDS = [
  { id: 'all', label: 'All wards' },
  { id: '1', label: 'Ward 1' },
  { id: '2', label: 'Ward 2' },
  { id: '3', label: 'Ward 3' },
]
const FOLD_OUT = 'Ward officers'
const SCHOOL_DISTRICT = new Set(['School Board'])

// The city's seats, then the school district's, each in the order the export lists them.
function groupBodies(bodies: string[]) {
  return [
    { title: 'City', bodies: bodies.filter((b) => !SCHOOL_DISTRICT.has(b)) },
    { title: 'School District', bodies: bodies.filter((b) => SCHOOL_DISTRICT.has(b)) },
  ].filter((group) => group.bodies.length > 0)
}
const LINK = 'font-medium text-primary underline underline-offset-4 hover:no-underline'

// What one seat's row and card both show.
function seatDetails(official: Official, elections: Election[], ward: string, today: Date) {
  const seatWard = wardOf(official.seat)
  const mine = ward !== 'all' && (seatWard === 'at-large' || seatWard === Number(ward))
  const left = official.term_ends ? monthsLeft(official.term_ends, today) : null
  return {
    mine,
    seat: (
      <>
        {official.seat}
        {mine && (
          <span className="block text-xs font-semibold text-primary">
            {seatWard === 'at-large' ? 'Every ward' : 'Your ward'}
          </span>
        )}
      </>
    ),
    holder: (
      <>
        <span className="font-medium">{official.holder}</span>
        {official.note && (
          <span className="block text-sm text-muted-foreground">{official.note}</span>
        )}
      </>
    ),
    termEnds: official.term_ends && longMonthYear(official.term_ends),
    timeLeft: left !== null && (left < 0 ? 'Ended' : left === 0 ? 'Ends this month' : `${left} mo`),
    how: official.race ? (
      <Link href={`/elections#${raceAnchorFor(elections, official.race)}`} className={LINK}>
        {howTheyGotTheSeat(official)}
      </Link>
    ) : (
      howTheyGotTheSeat(official)
    ),
  }
}

// A table from the `sm` width up, and a card for each seat below it. `Heading` is the level
// that fits where the table sits.
function SeatTable({
  title,
  rows,
  elections,
  ward = 'all',
  today,
  Heading = 'h2',
}: {
  title: string
  rows: Official[]
  elections: Election[]
  ward?: string
  today: Date
  Heading?: 'h2' | 'h3'
}) {
  const seats = rows.map((official) => seatDetails(official, elections, ward, today))
  return (
    <section className="flex flex-col gap-2">
      <Heading className={Heading === 'h2' ? 'text-display-3' : 'text-xl font-semibold'}>
        {title}{' '}
        <span className="text-base font-normal text-muted-foreground">
          · {rows.length} {rows.length === 1 ? 'seat' : 'seats'}
        </span>
      </Heading>
      <div className="hidden sm:block">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Seat</TableHead>
              <TableHead>Holder</TableHead>
              <TableHead>Term ends</TableHead>
              <TableHead>Time left</TableHead>
              <TableHead>How they got the seat</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {seats.map((seat, i) => (
              <TableRow
                key={i}
                className={cn(seat.mine && 'bg-accent')}
                data-mine={seat.mine || undefined}
              >
                <TableCell>{seat.seat}</TableCell>
                <TableCell className="whitespace-normal">{seat.holder}</TableCell>
                <TableCell>{seat.termEnds}</TableCell>
                <TableCell className="tabular-nums">{seat.timeLeft}</TableCell>
                <TableCell className="whitespace-normal">{seat.how}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul aria-label={`${title} cards`} className="m-0 flex list-none flex-col gap-3 p-0 sm:hidden">
        {seats.map((seat, i) => (
          <li
            key={i}
            className={cn(
              'flex flex-col gap-1 rounded-xl p-4 text-sm ring-1 ring-foreground/10',
              seat.mine && 'bg-accent',
            )}
          >
            <p className="text-muted-foreground">{seat.seat}</p>
            <p className="text-base">{seat.holder}</p>
            {seat.termEnds && (
              <p>
                Term ends {seat.termEnds}
                {seat.timeLeft && ` · ${seat.timeLeft}`}
              </p>
            )}
            <p>{seat.how}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}

// `block` is null while the file is on its way, and when there is no date to give.
function OfficialsHeader({ block, undated }: { block: OfficialsBlock | null; undated: boolean }) {
  return (
    <header>
      <p className="eyebrow">Government</p>
      <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
        <h1 className="text-display-2">Who Represents Lebanon</h1>
        {block?.stub && <SampleBadge />}
      </div>
      {!undated && (
        <p className="mt-2 max-w-prose text-muted-foreground">
          {block?.stub && 'Every name and date on this page is made up to show the layout. '}
          Who holds each elected seat, as of{' '}
          <Figure value={block && longDate(block.as_of)} className="min-w-36" />. Resignations and
          appointments since then are not shown.
        </p>
      )}
    </header>
  )
}

// The header and notes around whatever stands for the seats, so the loaded and the waiting page
// cannot drift apart.
export function OfficialsFrame({
  block,
  undated = false,
  notes = true,
  children,
}: {
  block: OfficialsBlock | null
  undated?: boolean
  notes?: boolean
  children: ReactNode
}) {
  return (
    <div className="flex flex-col gap-8">
      <OfficialsHeader block={block} undated={undated} />
      {children}
      {notes && <OfficialsNotes />}
    </div>
  )
}

// Where to find the other representatives, and how the figures are counted.
function OfficialsNotes() {
  return (
    <>
      <p className="text-sm">
        <a href="https://www.lebanonnh.gov/586" className={LINK}>
          State and federal representatives
        </a>{' '}
        are on the city&apos;s page.
      </p>
      <AboutTheseNumbers source={CLERK_RESULTS} aboutHref="/about#elections">
        <p className="mt-2">
          Who won a seat, and by how much, comes from the City Clerk&apos;s results. The margin is
          how many more votes the last winner got than the first candidate to miss out. Time left is
          whole months from this month to the month the term ends.
        </p>
      </AboutTheseNumbers>
    </>
  )
}

// The first of this month, for the months left in a term. The month is read in the browser, so a
// page built last month does not show last month's count. Until then, and in the built page, it is
// the month the data is as of. `now` is for tests.
function useThisMonth(asOfDate: string, now?: Date) {
  const asOf = new Date(`${asOfDate}T12:00:00`)
  const thisMonth = useSyncExternalStore(
    () => () => {},
    () => new Date().getFullYear() * 12 + new Date().getMonth(),
    () => asOf.getFullYear() * 12 + asOf.getMonth(),
  )
  return now ?? new Date(Math.floor(thisMonth / 12), thisMonth % 12, 1)
}

// Who holds each seat, and how long is left. `now` is for tests.
export function OfficialsView({
  block,
  elections,
  now,
}: {
  block: OfficialsBlock
  // For the link to each race's card.
  elections: Election[]
  now?: Date
}) {
  const [ward, setWard] = useState('all')
  const today = useThisMonth(block.as_of, now)

  const bodies = [...new Set(block.officials.map((o) => o.body))].filter((b) => b !== FOLD_OUT)
  const wardOfficers = block.officials.filter((o) => o.body === FOLD_OUT)
  return (
    <OfficialsFrame block={block}>
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm font-medium">Your ward</span>
        <Tabs variant="pill" items={WARDS} value={ward} onChange={setWard} />
      </div>
      {groupBodies(bodies).map((group) => (
        <section key={group.title} className="flex flex-col gap-6">
          <h2 className="text-display-3">{group.title}</h2>
          {group.bodies.map((body) => (
            <SeatTable
              elections={elections}
              key={body}
              Heading="h3"
              title={body}
              rows={block.officials.filter((o) => o.body === body)}
              ward={ward}
              today={today}
            />
          ))}
        </section>
      ))}
      {wardOfficers.length > 0 && (
        <details className="border-t border-border pt-3 text-sm">
          <summary className="cursor-pointer font-medium text-primary">Ward Officers</summary>
          <p className="mt-2 text-muted-foreground">
            Ward officers run the polls: supervisors of the checklist, ward clerks and moderators.
          </p>
          <div className="mt-3">
            <SeatTable
              elections={elections}
              Heading="h3"
              title="Ward Officers"
              rows={wardOfficers}
              ward={ward}
              today={today}
            />
          </div>
        </details>
      )}
    </OfficialsFrame>
  )
}
