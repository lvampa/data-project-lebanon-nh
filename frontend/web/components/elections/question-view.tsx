'use client'
import Link from 'next/link'
import { ResultChip } from '@/components/elections/result-chip'
import { SampleBadge } from '@/components/sample-badge'
import { findQuestion, questionTitle } from '@/lib/elections/questions'
import { summarizeQuestion } from '@/lib/elections/results'
import { count, longDate, percent } from '@/lib/elections/turnout'
import type { ElectionsFile } from '@/lib/elections/types'

const LINK = 'font-medium text-primary underline underline-offset-4 hover:no-underline'
const BODY = { city: 'City', school: 'School district' }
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

// One ballot question: its result by ward, and what the sample ballots add. Anything the page does
// not have is left out, and the missing wording and threshold are said in words.
export function QuestionView({ id, data }: { id: string | null; data: ElectionsFile }) {
  const entry = findQuestion(data, id)
  if (!entry) return <NotFound />
  const { question: q, date } = entry
  const { yes, no, share } = summarizeQuestion(q)
  // A title or summary is shown only once a person has checked it.
  const checked = q.reviewed === true
  const title = questionTitle(q)
  const eyebrow = [q.body && BODY[q.body], checked && q.title ? q.name : null].filter(Boolean)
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
        {eyebrow.length > 0 && <p className="eyebrow mt-4">{eyebrow.join(' · ')}</p>}
        <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
          <h1 className="text-display-2">{title}</h1>
          {q.stub && <SampleBadge />}
        </div>
      </header>

      <Block title="Result">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <ResultChip passed={entry.passed} />
          <span className="tabular-nums">
            {count(yes)} yes · {count(no)} no
            {share !== null && ` · ${percent(share)} yes`}
          </span>
        </div>
        {q.threshold === null ? (
          <p className="text-sm text-muted-foreground">
            Result not shown: the share needed to pass isn&apos;t on record.
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">
            Needed: {q.threshold === 0.5 ? 'a majority' : `${Math.round(q.threshold * 100)}% yes`}
            {q.threshold_source === 'ballot' && ', from the ballot'}
          </p>
        )}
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

      {checked && q.summary && (
        <Block title="What it does">
          <p className="max-w-prose">{q.summary}</p>
          <p className="text-sm text-muted-foreground">Written by AI and checked by a person.</p>
        </Block>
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
      {q.text ? (
        <details className="border-t border-border pt-3 text-sm">
          <summary className="cursor-pointer font-medium text-primary">Full text</summary>
          <p className="mt-2 max-w-prose">{q.text}</p>
        </details>
      ) : (
        <p className="max-w-prose text-sm text-muted-foreground">
          The clerk&apos;s results don&apos;t include this question&apos;s wording. We&apos;re
          adding it from the sample ballots.
        </p>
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
