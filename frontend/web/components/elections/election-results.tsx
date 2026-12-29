import Link from 'next/link'
import type { ReactNode } from 'react'
import { Check } from 'lucide-react'
import { Badge } from '@project/ui/components/ui/badge'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { Await } from '@/components/data-status'
import type { DataState } from '@/components/use-data-file'
import { MissingWording } from '@/components/elections/missing-wording'
import { OfficialsLink } from '@/components/elections/officials-link'
import { ResultChip } from '@/components/elections/result-chip'
import { ElectionSource } from '@/components/elections/election-source'
import { BodyChip } from '@/components/elections/body-chip'
import { PartyChip } from '@/components/elections/party-chip'
import { questionIds, questionTitle, raceAnchors } from '@/lib/elections/questions'
import { neededToPass, summarizeQuestion, summarizeRace } from '@/lib/elections/results'
import { cityTotals, count, isCounted, percent } from '@/lib/elections/turnout'
import type {
  CountedElection,
  Election,
  ElectionsFile,
  Question,
  Race,
  WardVotes,
} from '@/lib/elections/types'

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

export function RaceCard({
  race,
  anchor,
  election,
  children,
}: {
  race: Race
  anchor: string
  election: Election
  children?: ReactNode
}) {
  const { ordered, uncontested, margin } = summarizeRace(race)
  // A city sheet counts every vote for the seat. A state election's sheet has Lebanon's votes
  // only, so it cannot say who won.
  const wholeVote = election.kind === 'city'
  // A sheet can have a write-in row for each seat, so names repeat.
  const rows = ordered.map((row, i) => ({
    key: `${i}-${row.name}`,
    wards: row.wards,
    total: row.total,
    label: (
      <span className={row.won && wholeVote ? 'font-semibold' : undefined}>
        {row.won && wholeVote && (
          <Check aria-label="Won" role="img" className="mr-1.5 inline size-4" />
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
          {/* A state election's sheet gives no term or seat count. */}
          {wholeVote && (
            <div className="text-sm text-muted-foreground">
              {race.term && `${race.term} · `}
              {race.seats} {race.seats === 1 ? 'seat' : 'seats'}
            </div>
          )}
        </div>
        {(!wholeVote || uncontested) && (
          <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
            {race.ballot && <PartyChip ballot={race.ballot} />}
            {!wholeVote && <Badge variant="secondary">Lebanon only</Badge>}
            {uncontested && <Badge variant="secondary">Uncontested</Badge>}
          </div>
        )}
      </header>
      <VotesTable heading="Candidate" rows={rows} />
      {wholeVote && margin !== null && (
        <p className="text-sm text-muted-foreground">
          {margin === 0
            ? 'Tied for the last seat.'
            : `${race.seats > 1 ? 'Last seat won' : 'Won'} by ${count(margin)} votes.`}
        </p>
      )}
      {children}
      <ElectionSource election={election} />
    </article>
  )
}

function QuestionCard({
  question,
  id,
  election,
}: {
  question: Question
  id: string
  election: Election
}) {
  const { yes, no, share, passed } = summarizeQuestion(question)
  return (
    <article className={CARD}>
      <header className="flex items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-base font-semibold">{questionTitle(question)}</h3>
          <BodyChip body={question.body} />
        </div>
        <ResultChip passed={passed} />
      </header>
      {question.text ? <p className="text-sm">{question.text}</p> : <MissingWording />}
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
            : question.threshold !== null && ` · needed ${neededToPass(question.threshold)}`}
        </p>
      )}
      <Link
        href={`/elections/question?id=${encodeURIComponent(id)}`}
        className="w-fit text-sm font-medium text-primary underline underline-offset-4 hover:no-underline"
      >
        Details
      </Link>
      <ElectionSource election={election} />
    </article>
  )
}

type Population = ElectionsFile['population']

function residentsIn(population: Population | undefined, date: string): number | null {
  if (!population) return null
  const year = Number(date.slice(0, 4))
  const lebanon = population.places.find((place) => place.name === 'Lebanon')?.values ?? []
  const index = population.years.findLastIndex((y, i) => y <= year && lebanon[i] != null)
  return index >= 0 ? lebanon[index] : null
}

// Each winner's votes as a share of ballots and registered voters. A ward race counts that
// ward's ballots and checklist. There is no ward population, so a ward race shows no share of
// residents.
function WinnerReach({
  race,
  election,
  residents,
}: {
  race: Race
  election: CountedElection
  residents: number | null
}) {
  const ward = /^ward (\d)/i.exec(race.office)?.[1]
  const counts = ward ? election.wards[Number(ward) - 1] : null
  const city = cityTotals(election)
  const ballots = counts ? counts.ballots : city.ballots
  const checklist = counts ? counts.checklist : city.checklist
  const where = ward ? `Ward ${ward} ` : ''
  const winners = summarizeRace(race).ordered.filter((row) => row.won)
  if (winners.length === 0) return null
  return (
    <ul className="flex flex-col gap-1 border-t border-border pt-2.5 text-sm">
      {winners.map((winner, i) => (
        <li key={`${i}-${winner.name}`}>
          <span className="font-semibold">{winner.name}</span>
          <span className="block text-muted-foreground">
            {percent(winner.total / ballots)} of {where}ballots ·{' '}
            {percent(winner.total / checklist)} of {where}registered voters
            {!ward && residents ? ` · ${percent(winner.total / residents)} of residents` : ''}
          </span>
        </li>
      ))}
    </ul>
  )
}

const isSchoolRace = (race: Race) => /school/i.test(race.office)

const SECTIONS = [
  {
    id: 'results-heading',
    title: 'Elected Official Race Results',
    none: 'No races for elected office on this ballot.',
  },
  {
    id: 'school-heading',
    title: 'School Board Results',
    none: 'No school board seats on this ballot.',
  },
  {
    id: 'ballot-heading',
    title: 'Ballot Question Results',
    none: 'No ballot questions in this election.',
  },
] as const

function ResultsSection({
  section,
  election,
  has,
  children,
}: {
  section: (typeof SECTIONS)[number]
  election: DataState<Election>
  // Whether the picked election has anything for this section. Without it, a line says so.
  has: (picked: Election) => boolean
  children: (picked: Election) => ReactNode
}) {
  return (
    <section aria-labelledby={section.id} className="flex flex-col gap-4">
      <h2 id={section.id} className="scroll-mt-24 text-display-3">
        {section.title}
      </h2>
      <Await states={[election]} reserve="min-h-80">
        {([picked]) =>
          has(picked) ? (
            children(picked)
          ) : (
            <p className="text-sm text-muted-foreground">{emptyLine(picked, section.none)}</p>
          )
        }
      </Await>
    </section>
  )
}

function emptyLine(election: Election, none: string) {
  if (hasResults(election)) return none
  return election.kind === 'city'
    ? "Results for this election aren't published here yet."
    : 'No results here for this election.'
}

// The picked election's city races, school board races and ballot questions, each its own
// section. `population` adds each citywide winner's share of residents.
export function ElectionResults({
  election,
  population,
}: {
  election: DataState<Election>
  population?: Population
}) {
  const [city, school, ballot] = SECTIONS
  return (
    <>
      <ResultsSection section={city} election={election} has={(e) => hasRaces(e, false)}>
        {(picked) => <Races election={picked} population={population} school={false} />}
      </ResultsSection>
      <ResultsSection section={school} election={election} has={(e) => hasRaces(e, true)}>
        {(picked) => <Races election={picked} population={population} school />}
      </ResultsSection>
      <ResultsSection
        section={ballot}
        election={election}
        has={(e) => (e.questions?.length ?? 0) > 0}
      >
        {(picked) => <Questions election={picked} />}
      </ResultsSection>
    </>
  )
}

function hasRaces(election: Election, school: boolean) {
  return (election.races ?? []).some((race) => isSchoolRace(race) === school)
}

export function hasResults(election: Election): boolean {
  return (election.races?.length ?? 0) + (election.questions?.length ?? 0) > 0
}

function Races({
  election,
  population,
  school,
}: {
  election: Election
  population?: Population
  school: boolean
}) {
  const races = election.races ?? []
  // Anchors count every race of the election, so a link to one keeps working.
  const anchors = raceAnchors(
    election.date,
    races.map((race) => race.office),
  )
  const shown = races
    .map((race, i) => ({ race, anchor: anchors[i] }))
    .filter(({ race }) => isSchoolRace(race) === school)
  const residents = residentsIn(population, election.date)
  return (
    <>
      <div className={GRID}>
        {shown.map(({ race, anchor }) => (
          <RaceCard key={anchor} race={race} anchor={anchor} election={election}>
            {isCounted(election) && election.kind === 'city' && (
              <WinnerReach race={race} election={election} residents={residents} />
            )}
          </RaceCard>
        ))}
      </div>
      {election.kind === 'city' ? (
        <OfficialsLink />
      ) : (
        <p className="max-w-prose text-sm text-muted-foreground">
          The clerk&apos;s sheet counts Lebanon&apos;s votes only. Who won is decided by the whole
          state, county or district, so no winner is marked here.
        </p>
      )}
    </>
  )
}

function Questions({ election }: { election: Election }) {
  const questions = election.questions ?? []
  const ids = questionIds(election.date, questions)
  return (
    <div className={GRID}>
      {questions.map((question, i) => (
        <QuestionCard
          key={`${i}-${question.name}`}
          question={question}
          id={ids[i]}
          election={election}
        />
      ))}
    </div>
  )
}
