'use client'
import { useState } from 'react'
import Link from 'next/link'
import { Tabs } from '@project/ui/components/ui/tabs'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { Button } from '@project/ui/components/ui/button'
import { AiChip } from '@/components/elections/ai-chip'
import { BodyChip } from '@/components/elections/body-chip'
import { ResultChip } from '@/components/elections/result-chip'
import { allQuestions, BODY_LABEL } from '@/lib/elections/questions'
import { summarizeQuestion } from '@/lib/elections/results'
import { percent } from '@/lib/elections/turnout'
import type { ElectionsFile } from '@/lib/elections/types'

const RESULTS = [
  { id: 'all', label: 'All' },
  { id: 'passed', label: 'Passed' },
  { id: 'failed', label: 'Failed' },
]
const FIRST = 15

// Every ballot question, newest first, with filters for the result, the body and the year.
export function QuestionsList({ data }: { data: ElectionsFile }) {
  const [result, setResult] = useState('all')
  const [year, setYear] = useState('all')
  const [body, setBody] = useState('all')
  const [all, setAll] = useState(false)

  const entries = allQuestions(data)
  const years = [...new Set(entries.map((e) => e.date.slice(0, 4)))].sort().reverse()
  // The tabs offer only the bodies on record, and hide when there is nothing to choose between.
  const bodies = Object.entries(BODY_LABEL)
    .filter(([id]) => entries.some((e) => e.question.body === id))
    .map(([id, label]) => ({ id, label }))
  const shown = entries.filter(
    (e) =>
      (result === 'all' || (result === 'passed' ? e.passed === true : e.passed === false)) &&
      (body === 'all' || e.question.body === body) &&
      (year === 'all' || e.date.startsWith(year)),
  )
  const rows = all ? shown : shown.slice(0, FIRST)

  return (
    <section aria-labelledby="decided-heading" className="flex flex-col gap-4">
      <div>
        <h2 id="decided-heading" className="text-display-3">
          What voters decided
        </h2>
        <p className="mt-1 max-w-prose text-sm text-muted-foreground">
          Every ballot question since 2015. A result shows only when the share needed to pass is on
          record.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Tabs variant="pill" items={RESULTS} value={result} onChange={setResult} />
        {bodies.length > 1 && (
          <Tabs
            variant="pill"
            items={[{ id: 'all', label: 'Every body' }, ...bodies]}
            value={body}
            onChange={setBody}
          />
        )}
        <label className="flex items-center gap-2 text-sm">
          Year
          <select
            value={year}
            onChange={(event) => setYear(event.target.value)}
            className="h-8 rounded-lg border border-input bg-background px-2.5 text-sm"
          >
            <option value="all">All years</option>
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </label>
      </div>
      {shown.length === 0 ? (
        <p role="status" className="text-sm">
          No questions match those filters.
        </p>
      ) : (
        <Table className="tabular-nums">
          <TableHeader>
            <TableRow>
              <TableHead>Date</TableHead>
              <TableHead>Question</TableHead>
              <TableHead>Result</TableHead>
              <TableHead className="text-right">Yes</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((entry) => {
              const { share } = summarizeQuestion(entry.question)
              return (
                <TableRow key={entry.id}>
                  <TableCell>{entry.date}</TableCell>
                  <TableCell className="whitespace-normal">
                    <span className="mr-2">{entry.question.name}</span>
                    <BodyChip body={entry.question.body} />
                    {entry.question.text && entry.question.ai_title && (
                      <span className="mt-1 flex flex-wrap items-center gap-2 text-muted-foreground">
                        <AiChip what="title" />
                        {entry.question.ai_title}
                      </span>
                    )}
                  </TableCell>
                  <TableCell>
                    <ResultChip passed={entry.passed} />
                  </TableCell>
                  <TableCell className="text-right">
                    {share === null ? null : percent(share)}
                  </TableCell>
                  <TableCell>
                    <Link
                      href={`/elections/question?id=${encodeURIComponent(entry.id)}`}
                      className="font-medium text-primary underline underline-offset-4 hover:no-underline"
                      aria-label={`Details of ${entry.question.name}, ${entry.date}`}
                    >
                      Details
                    </Link>
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      )}
      {!all && shown.length > FIRST && (
        <Button variant="outline" className="w-fit" onClick={() => setAll(true)}>
          Show all {shown.length}
        </Button>
      )}
    </section>
  )
}
