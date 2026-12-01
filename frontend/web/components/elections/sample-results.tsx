'use client'
import { Badge } from '@project/ui/components/ui/badge'
import { summarizeQuestion, summarizeRace } from '@/lib/elections/results'
import { SAMPLE_QUESTIONS, SAMPLE_RACES } from '@/lib/elections/sample'
import type { SampleQuestion, SampleRace } from '@/lib/elections/sample'
import { count, percent } from '@/lib/elections/turnout'

const CARD = 'flex flex-col gap-2.5 rounded-xl border border-border bg-card p-4.5 shadow-md'
const WARDS = ['Ward 1', 'Ward 2', 'Ward 3']

function RaceCard({ race }: { race: SampleRace }) {
  const { ordered, uncontested, margin, mostVotes } = summarizeRace(race)
  return (
    <article className={CARD}>
      <header className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold">{race.office}</h3>
          <div className="text-sm text-muted-foreground">
            {race.term} · vote for {race.seats}
          </div>
        </div>
        {uncontested && (
          <Badge variant="secondary" className="shrink-0">
            Uncontested
          </Badge>
        )}
      </header>
      {ordered.map((row, i) => (
        <div key={row.name}>
          {!uncontested && i === race.seats && !row.writeIn && (
            <div className="mb-1.5 border-t border-dashed border-border text-xs text-muted-foreground">
              {race.seats} {race.seats === 1 ? 'seat' : 'seats'}
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5">
            <span className="text-sm font-medium">
              {row.won && (
                <span aria-label="Won" role="img" className="mr-1.5 font-bold text-chart-4">
                  ✓
                </span>
              )}
              {row.name}
            </span>
            <span className="text-sm tabular-nums">
              {count(row.total)}
              <small className="ml-1.5 text-xs text-muted-foreground">{percent(row.share)}</small>
            </span>
            <div className="h-2.5 w-full overflow-hidden rounded-sm bg-muted">
              <div
                className={`h-full rounded-sm ${row.won ? 'bg-chart-1' : 'bg-chart-1/40'}`}
                style={{ width: `${(row.total / mostVotes) * 100}%` }}
              />
            </div>
          </div>
        </div>
      ))}
      {margin && (
        <p className="text-sm text-muted-foreground">
          {race.seats > 1 ? 'Last seat won' : 'Won'} by {count(margin.votes)} votes (
          {margin.points.toFixed(1)} points).
        </p>
      )}
      <details className="text-sm">
        <summary className="cursor-pointer font-medium text-primary">Votes by ward</summary>
        <table className="mt-2 w-full tabular-nums">
          <thead>
            <tr className="text-muted-foreground">
              <th className="py-1 text-left font-medium">Candidate</th>
              {WARDS.map((w) => (
                <th key={w} className="py-1 text-right font-medium">
                  {w}
                </th>
              ))}
              <th className="py-1 text-right font-medium">Total</th>
            </tr>
          </thead>
          <tbody>
            {ordered.map((row) => (
              <tr key={row.name} className="border-t border-border">
                <td className="py-1">{row.name}</td>
                {row.wards.map((v, i) => (
                  <td key={i} className="py-1 text-right">
                    {count(v)}
                  </td>
                ))}
                <td className="py-1 text-right">{count(row.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </article>
  )
}

function QuestionCard({ question }: { question: SampleQuestion }) {
  const { yes, no, share, passed, yesByWard } = summarizeQuestion(question)
  return (
    <article className={CARD}>
      <header className="flex items-start justify-between gap-3">
        <h3 className="text-base font-semibold">{question.name}</h3>
        <span className="shrink-0 text-sm font-semibold">{passed ? '✓ Passed' : '✗ Failed'}</span>
      </header>
      {question.text ? (
        <p className="text-sm">{question.text}</p>
      ) : (
        <p className="text-sm text-muted-foreground">Full text not published.</p>
      )}
      <div
        role="img"
        aria-label={`Yes ${percent(share)}, No ${percent(1 - share)}`}
        className="relative flex h-7 overflow-hidden rounded-md text-sm font-semibold text-primary-foreground"
      >
        <div className="flex items-center bg-chart-1 px-2" style={{ width: `${share * 100}%` }}>
          Yes {percent(share)}
        </div>
        <div
          className="flex items-center justify-end bg-chart-2 px-2"
          style={{ width: `${(1 - share) * 100}%` }}
        >
          No {percent(1 - share)}
        </div>
        <i
          aria-hidden
          className="absolute inset-y-0 w-0.5 bg-foreground"
          style={{ left: `calc(${question.threshold * 100}% - 1px)` }}
        />
      </div>
      <div className="text-sm text-muted-foreground">
        {count(yes)} yes, {count(no)} no · needed{' '}
        {question.threshold === 0.5 ? 'a majority' : `${Math.round(question.threshold * 100)}% yes`}
      </div>
      <details className="text-sm">
        <summary className="cursor-pointer font-medium text-primary">Yes share by ward</summary>
        <table className="mt-2 w-full tabular-nums">
          <thead>
            <tr className="text-muted-foreground">
              <th />
              {WARDS.map((w) => (
                <th key={w} className="py-1 text-right font-medium">
                  {w}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="border-t border-border">
              <td className="py-1">Yes</td>
              {yesByWard.map((value, i) => (
                <td key={i} className="py-1 text-right">
                  {percent(value)}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </details>
    </article>
  )
}

// Race cards and ballot question cards, from sample data until the pipeline reads the City
// Clerk's sheets. The badge says so, so no visitor takes the names or numbers for real.
export function SampleResults() {
  return (
    <section aria-labelledby="results-heading" className="flex flex-col gap-4">
      <div>
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 id="results-heading" className="text-display-3">
            Race results and ballot questions
          </h2>
          <Badge variant="outline">Sample data</Badge>
        </div>
        <p className="mt-1 max-w-prose text-sm text-muted-foreground">
          Every name and number in this section is made up to show the layout. Results from the City
          Clerk&apos;s sheets will replace them.
        </p>
      </div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {SAMPLE_RACES.map((race) => (
          <RaceCard key={race.office} race={race} />
        ))}
      </div>
      <p className="text-sm text-muted-foreground">
        The line on each ballot question marks the share of Yes votes it needed to pass.
      </p>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {SAMPLE_QUESTIONS.map((question) => (
          <QuestionCard key={question.name} question={question} />
        ))}
      </div>
    </section>
  )
}
