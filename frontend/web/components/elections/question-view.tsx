'use client'
import Link from 'next/link'
import { AiChip } from '@/components/elections/ai-chip'
import { BodyChip } from '@/components/elections/body-chip'
import { ResultChip } from '@/components/elections/result-chip'
import { SampleBadge } from '@/components/sample-badge'
import { findQuestion } from '@/lib/elections/questions'
import { summarizeQuestion } from '@/lib/elections/results'
import { count, longDate, percent } from '@/lib/elections/turnout'
import type { ElectionsFile, Question } from '@/lib/elections/types'

const LINK = 'font-medium text-primary underline underline-offset-4 hover:no-underline'
const WARDS = ['Ward 1', 'Ward 2', 'Ward 3']
const CLERK = 'https://www.lebanonnh.gov/592/Election-Results'

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-1">
      <h2 className="text-base font-semibold">{title}</h2>
      {children}
    </section>
  )
}

function NotFound() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-display-2">We don&apos;t have a question with that ID</h1>
      <Link href="/elections" className={LINK}>
        ← All elections
      </Link>
    </div>
  )
}

// What it took to pass, or why no result is shown.
function passRule(q: Question): string {
  if (q.body === 'state')
    return "A statewide vote decides this question. These are Lebanon's votes."
  if (q.threshold === null) return "Result not shown: the share needed to pass isn't on record."
  const needed = q.threshold === 0.5 ? 'a majority' : `${Math.round(q.threshold * 100)}% yes`
  return `Needed: ${needed}${q.threshold_source === 'ballot' ? ', from the ballot' : ''}`
}

// One ballot question: its result by ward, and what the sample ballots add. Anything the page does
// not have is left out, and the missing wording and threshold are said in words.
export function QuestionView({ id, data }: { id: string | null; data: ElectionsFile }) {
  const entry = findQuestion(data, id)
  if (!entry) return <NotFound />
  const { question: q, date } = entry
  const { yes, no, share } = summarizeQuestion(q)
  const state = q.body === 'state'
  // The summary is only ever read beside the wording it summarizes.
  const summary = q.text && (q.ai_title || q.ai_summary)
  const wardShares = q.yes.map((v, i) => {
    const total = (v ?? 0) + (q.no[i] ?? 0)
    return total > 0 ? (v ?? 0) / total : null
  })
  return (
    <div className="flex flex-col gap-8">
      <header>
        <Link href="/elections" className={LINK}>
          ← Elections · {longDate(date)}
        </Link>
        <p className="eyebrow mt-4">Ballot question</p>
        <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
          <h1 className="text-display-2">{q.name}</h1>
          <BodyChip body={q.body} />
          {q.stub && <SampleBadge />}
        </div>
      </header>

      <Block title={state ? "Lebanon's vote" : 'Result'}>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <ResultChip passed={entry.passed} />
          <span className="tabular-nums">
            {count(yes)} yes · {count(no)} no
            {share !== null && ` · ${percent(share)} yes`}
          </span>
        </div>
        <p className="text-sm text-muted-foreground">{passRule(q)}</p>
        <ul className="mt-2 flex flex-col gap-2">
          {WARDS.map((ward, i) => (
            <li key={ward}>
              <div className="flex justify-between text-sm">
                <span>{ward}</span>
                <span className="tabular-nums text-muted-foreground">
                  {wardShares[i] === null ? null : `${percent(wardShares[i])} yes`}
                </span>
              </div>
              <div className="h-2.5 overflow-hidden rounded-sm bg-muted">
                <div
                  className="h-full rounded-sm bg-chart-1"
                  style={{ width: `${(wardShares[i] ?? 0) * 100}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      </Block>

      {q.text ? (
        <Block title="Ballot wording">
          <p className="max-w-prose">{q.text}</p>
        </Block>
      ) : (
        <p className="max-w-prose text-sm text-muted-foreground">
          The clerk&apos;s results don&apos;t include this question&apos;s wording. We&apos;re
          adding it from the sample ballots.
        </p>
      )}
      {summary && (
        <section aria-label="AI summary" className="flex flex-col gap-1.5">
          <div>
            <AiChip what="summary" />
          </div>
          {q.ai_title && <h2 className="text-base font-semibold">{q.ai_title}</h2>}
          {q.ai_summary && <p className="max-w-prose">{q.ai_summary}</p>}
          <details className="text-sm">
            <summary className="cursor-pointer font-medium text-primary">
              About this summary
            </summary>
            <p className="mt-1 text-muted-foreground">
              AI summaries are not verified. Use the original wording above for the exact text.
            </p>
          </details>
        </section>
      )}
      {q.cost && (
        <Block title="What it costs">
          <p>
            ${q.cost.amount.toLocaleString('en-US')}. Funding: {q.cost.funding}.
            {q.cost.from_taxes ? ' Paid from taxes.' : ''}
          </p>
        </Block>
      )}
      {q.effective && (
        <Block title="Takes effect">
          <p>{q.effective}</p>
        </Block>
      )}
      {q.recommendations && q.recommendations.length > 0 && (
        <Block title="Recommended by">
          {q.recommendations.map((r) => (
            <p key={r.by}>
              {r.by}, {r.yes} to {r.no}
            </p>
          ))}
        </Block>
      )}

      <Block title="Sources">
        <ul className="flex flex-col gap-1 text-sm">
          {q.source && (
            <li>
              <a href={q.source.url} className={LINK}>
                Sample ballot (PDF)
              </a>
              {q.source.page !== null && `, page ${q.source.page}`}
            </li>
          )}
          <li>
            <a href={CLERK} className={LINK}>
              City Clerk, election results
            </a>
          </li>
        </ul>
      </Block>
    </div>
  )
}
