'use client'
import { useState, useSyncExternalStore } from 'react'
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
import { SampleBadge } from '@/components/sample-badge'
import { raceAnchorFor } from '@/lib/elections/questions'
import { howTheyGotTheSeat, longMonthYear, monthsLeft, wardOf } from '@/lib/elections/officials'
import type { Election, Official, OfficialsBlock } from '@/lib/elections/types'

const WARDS = [
  { id: 'all', label: 'All wards' },
  { id: '1', label: 'Ward 1' },
  { id: '2', label: 'Ward 2' },
  { id: '3', label: 'Ward 3' },
]
const FOLD_OUT = 'Ward officers'
const LINK = 'font-medium text-primary underline underline-offset-4 hover:no-underline'

function SeatTable({
  title,
  rows,
  elections,
  ward,
  today,
}: {
  title: string
  rows: Official[]
  elections: Election[]
  ward: string
  today: Date
}) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-display-3">
        {title}{' '}
        <span className="text-base font-normal text-muted-foreground">
          · {rows.length} {rows.length === 1 ? 'seat' : 'seats'}
        </span>
      </h2>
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
          {rows.map((official, i) => {
            const seatWard = wardOf(official.seat)
            const mine = ward !== 'all' && (seatWard === 'at-large' || seatWard === Number(ward))
            const left = official.term_ends ? monthsLeft(official.term_ends, today) : null
            return (
              <TableRow key={i} className={cn(mine && 'bg-accent')} data-mine={mine || undefined}>
                <TableCell>{official.seat}</TableCell>
                <TableCell className="whitespace-normal">
                  <span className="font-medium">{official.holder}</span>
                  {official.note && (
                    <span className="block text-sm text-muted-foreground">{official.note}</span>
                  )}
                </TableCell>
                <TableCell>{official.term_ends && longMonthYear(official.term_ends)}</TableCell>
                <TableCell className="tabular-nums">
                  {left !== null &&
                    (left < 0 ? 'Ended' : left === 0 ? 'Ends this month' : `${left} mo`)}
                </TableCell>
                <TableCell className="whitespace-normal">
                  {official.race ? (
                    <Link
                      href={`/elections#${raceAnchorFor(elections, official.race)}`}
                      className={LINK}
                    >
                      {howTheyGotTheSeat(official)}
                    </Link>
                  ) : (
                    howTheyGotTheSeat(official)
                  )}
                </TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
    </section>
  )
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
  // The month is read in the browser, so a page built last month does not show last month's count.
  // Until then, and in the built page, it is the month the data is as of.
  const asOf = new Date(`${block.as_of}T12:00:00`)
  const thisMonth = useSyncExternalStore(
    () => () => {},
    () => new Date().getFullYear() * 12 + new Date().getMonth(),
    () => asOf.getFullYear() * 12 + asOf.getMonth(),
  )
  const today = now ?? new Date(Math.floor(thisMonth / 12), thisMonth % 12, 1)

  const bodies = [...new Set(block.officials.map((o) => o.body))].filter((b) => b !== FOLD_OUT)
  const wardOfficers = block.officials.filter((o) => o.body === FOLD_OUT)
  return (
    <div className="flex flex-col gap-8">
      <header>
        <p className="eyebrow">Elections</p>
        <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
          <h1 className="text-display-2">Who represents Lebanon</h1>
          {block.stub && <SampleBadge />}
        </div>
        <p className="mt-2 max-w-prose text-muted-foreground">
          {block.stub && 'Every name and date on this page is made up to show the layout. '}
          Each seat, who holds it, when the term ends, and how they got it.
        </p>
      </header>
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm font-medium">Pick your ward</span>
        <Tabs variant="pill" items={WARDS} value={ward} onChange={setWard} />
      </div>
      {bodies.map((body) => (
        <SeatTable
          elections={elections}
          key={body}
          title={body}
          rows={block.officials.filter((o) => o.body === body)}
          ward={ward}
          today={today}
        />
      ))}
      {wardOfficers.length > 0 && (
        <details className="border-t border-border pt-3 text-sm">
          <summary className="cursor-pointer font-medium text-primary">Ward officers</summary>
          <div className="mt-3">
            <SeatTable
              elections={elections}
              title="Ward officers"
              rows={wardOfficers}
              ward={ward}
              today={today}
            />
          </div>
        </details>
      )}
      <p className="text-sm">
        <a href="https://www.lebanonnh.gov/586" className={LINK}>
          State and federal representatives
        </a>{' '}
        are on the city&apos;s page.
      </p>
      <AboutTheseNumbers
        source={{
          name: "City Clerk's election results",
          href: 'https://www.lebanonnh.gov/592/Election-Results',
        }}
        aboutHref="/about#elections"
      >
        <p className="mt-2">
          Who won a seat, and by how much, comes from the City Clerk&apos;s results. The margin is
          the last winner&apos;s votes over the first candidate to miss out. Time left is whole
          months from this month to the month the term ends. A resignation or an appointment since
          the election is not shown.
        </p>
      </AboutTheseNumbers>
    </div>
  )
}
