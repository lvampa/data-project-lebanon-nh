import Link from 'next/link'
import { Badge } from '@project/ui/components/ui/badge'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { BodyChip } from '@/components/elections/body-chip'
import { questionIds, raceAnchors } from '@/lib/elections/questions'
import { summarizeQuestion, summarizeRace } from '@/lib/elections/results'
import { count, electionName, percent } from '@/lib/elections/turnout'
import type { Election, Question, Race, WardVotes } from '@/lib/elections/types'

const CARD = 'flex min-w-0 flex-col gap-2.5 rounded-xl border border-border bg-card p-4.5 shadow-md'
const GRID = 'grid gap-4 lg:grid-cols-2'

interface Row {
  key: string
  label: React.ReactNode
  wards: WardVotes
  total: number
}

function VotesTable({ heading, rows }: { heading: string; rows: Row[] }) {
  return (
    <Table className="tabular-nums">
      <TableHeader>
        <TableRow>
          <TableHead>{heading}</TableHead>
          {['Ward 1', 'Ward 2', 'Ward 3', 'Total'].map((column) => (
            <TableHead key={column} className="text-right">
              {column}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={row.key}>
            <TableCell>{row.label}</TableCell>
            {row.wards.map((votes, i) => (
              <TableCell key={i} className="text-right">
                {votes === null ? '-' : count(votes)}
              </TableCell>
            ))}
            <TableCell className="text-right font-semibold">{count(row.total)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

function RaceCard({ race, anchor }: { race: Race; anchor: string }) {
  const { ordered, uncontested, margin } = summarizeRace(race)
  // A sheet can have a write-in row for each seat, so names repeat.
  const rows = ordered.map((row, i) => ({
    key: `${i}-${row.name}`,
    wards: row.wards,
    total: row.total,
    label: (
      <span className={row.won ? 'font-semibold' : undefined}>
        {row.won && (
          <span aria-label="Won" role="img" className="mr-1.5 font-bold text-chart-4">
            ✓
          </span>
        )}
        {row.writeIn ? <i className="text-muted-foreground">Write-in votes</i> : row.name}
      </span>
    ),
  }))
  return (
    <article id={anchor} className={`${CARD} scroll-mt-24`}>
      <header className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold">{race.office}</h3>
          <div className="text-sm text-muted-foreground">
            {race.term && `${race.term} · `}
            {race.seats} {race.seats === 1 ? 'seat' : 'seats'}
          </div>
        </div>
        {uncontested && (
          <Badge variant="secondary" className="shrink-0">
            Uncontested
          </Badge>
        )}
      </header>
      <VotesTable heading="Candidate" rows={rows} />
      {margin !== null && (
        <p className="text-sm text-muted-foreground">
          {margin === 0
            ? 'Tied for the last seat.'
            : `${race.seats > 1 ? 'Last seat won' : 'Won'} by ${count(margin)} votes.`}
        </p>
      )}
    </article>
  )
}

function needed(threshold: number): string {
  return threshold === 0.5 ? 'a majority' : `${Math.round(threshold * 100)}% yes`
}

function QuestionCard({ question, id }: { question: Question; id: string }) {
  const { yes, no, share, passed } = summarizeQuestion(question)
  return (
    <article className={CARD}>
      <header className="flex items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-base font-semibold">{question.name}</h3>
          <BodyChip body={question.body} />
        </div>
        {passed !== null && (
          <span className="shrink-0 text-sm font-semibold">{passed ? '✓ Passed' : '✗ Failed'}</span>
        )}
      </header>
      {question.text ? (
        <p className="text-sm">{question.text}</p>
      ) : (
        <p className="text-sm text-muted-foreground">Full text not published.</p>
      )}
      <VotesTable
        heading="Vote"
        rows={[
          { key: 'yes', label: 'Yes', wards: question.yes, total: yes },
          { key: 'no', label: 'No', wards: question.no, total: no },
        ]}
      />
      {share !== null && (
        <p className="text-sm text-muted-foreground">
          {percent(share)} yes
          {question.body === 'state'
            ? " · Lebanon's vote on a statewide question"
            : question.threshold !== null && ` · needed ${needed(question.threshold)}`}
        </p>
      )}
      <Link
        href={`/elections/question?id=${encodeURIComponent(id)}`}
        className="w-fit text-sm font-medium text-primary underline underline-offset-4 hover:no-underline"
      >
        Details
      </Link>
    </article>
  )
}

// The races and ballot questions of the picked election. Only city elections are published.
export function ElectionResults({ election }: { election: Election }) {
  const races = election.races ?? []
  const questions = election.questions ?? []
  const ids = questionIds(election.date, questions)
  const anchors = raceAnchors(
    election.date,
    races.map((race) => race.office),
  )
  return (
    <section aria-labelledby="results-heading" className="flex flex-col gap-4">
      <div>
        <h2 id="results-heading" className="text-display-3">
          Race results and ballot questions
        </h2>
        <p className="mt-1 max-w-prose text-sm text-muted-foreground">
          The {electionName(election)}.
        </p>
      </div>
      {races.length === 0 && questions.length === 0 && (
        <p className="text-sm">
          {election.kind === 'city'
            ? "Results for this election aren't published here yet."
            : 'Race results are published here for city elections only.'}
        </p>
      )}
      {races.length > 0 && (
        <div className={GRID}>
          {races.map((race, i) => (
            <RaceCard key={`${i}-${race.office}`} race={race} anchor={anchors[i]} />
          ))}
        </div>
      )}
      {questions.length > 0 && (
        <div className={GRID}>
          {questions.map((question, i) => (
            <QuestionCard key={`${i}-${question.name}`} question={question} id={ids[i]} />
          ))}
        </div>
      )}
    </section>
  )
}
