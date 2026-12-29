'use client'
import { useState } from 'react'
import Link from 'next/link'
import { Check } from 'lucide-react'
import { AboutTheseNumbers } from '@project/ui/components/site/about-these-numbers'
import { Badge } from '@project/ui/components/ui/badge'
import { ColumnFilter, type FilterOption } from '@project/ui/components/data/column-filter'
import { TablePagination } from '@project/ui/components/data/table-pagination'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { ResultChip } from '@/components/elections/result-chip'
import { Await } from '@/components/data-status'
import type { DataState } from '@/components/use-data-file'
import { CLERK_RESULTS } from '@/lib/elections/clerk'
import { allResults, LEVEL_LABEL, type ResultRow } from '@/lib/elections/full-results'
import { longDate, percent } from '@/lib/elections/turnout'
import type { ElectionsFile } from '@/lib/elections/types'

const PAGE_SIZES = [20, 50]
// Two lines of header keep a column of short percents narrow.
const SHARE_HEAD = 'w-24 text-right whitespace-normal'

// "Mar 10, 2026", to keep the last column narrow.
const tableDate = (date: string): string =>
  new Date(`${date}T12:00:00`).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
const LINK = 'font-medium text-primary underline-offset-4 hover:underline'

const RESULTS: FilterOption[] = [
  { value: 'all', label: 'Every result' },
  { value: 'elected', label: 'Elected' },
  { value: 'led', label: 'Lebanon only' },
  { value: 'passed', label: 'Passed' },
  { value: 'failed', label: 'Failed' },
  { value: 'unknown', label: 'Result not shown' },
]

const isQuestion = (row: ResultRow) => row.type === 'question'

function resultOf({ outcome }: ResultRow): string {
  if (outcome.kind !== 'question') return outcome.kind
  return outcome.passed === null ? 'unknown' : outcome.passed ? 'passed' : 'failed'
}

export function FullResults({ file }: { file: DataState<ElectionsFile> }) {
  const questions = file.status === 'ready' ? allResults(file.data).filter(isQuestion) : []
  const unknown = questions.filter((r) => resultOf(r) === 'unknown').length
  return (
    <section aria-labelledby="decided-heading" className="flex flex-col gap-4">
      <h2 id="decided-heading" className="scroll-mt-24 text-display-3">
        Full Election Data
      </h2>
      <Await states={[file]} reserve="min-h-180">
        {([data]) => <ResultsTable rows={allResults(data)} />}
      </Await>
      <AboutTheseNumbers source={CLERK_RESULTS} aboutHref="/about#elections">
        <p className="mt-2">
          Every race and ballot question since 2015. A question&apos;s result shows only when the
          share needed to pass is on record. A state election&apos;s sheet counts Lebanon&apos;s
          votes only, so its races show who led in Lebanon. Residents count everyone, children too,
          from the Census estimate for that year, or the latest one out for a newer election.
          {unknown > 0 && ` ${unknown} of ${questions.length} questions have no result shown.`}
        </p>
      </AboutTheseNumbers>
    </section>
  )
}

function ResultsTable({ rows }: { rows: ResultRow[] }) {
  const [year, setYear] = useState('all')
  const [level, setLevel] = useState('all')
  const [result, setResult] = useState('all')
  // A change of filter goes back to the first page.
  const filterKey = `${year}|${level}|${result}`
  const [pageSize, setPageSize] = useState(PAGE_SIZES[0])
  const [paged, setPaged] = useState({ filterKey, page: 1 })
  const page = paged.filterKey === filterKey ? paged.page : 1

  // Each filter offers only what is on record.
  const years: FilterOption[] = [
    { value: 'all', label: 'Every year' },
    ...[...new Set(rows.map((r) => r.date.slice(0, 4)))].map((y) => ({ value: y, label: y })),
  ]
  const levels: FilterOption[] = [
    { value: 'all', label: 'Every level' },
    ...Object.entries(LEVEL_LABEL)
      .filter(([id]) => rows.some((r) => r.level === id))
      .map(([id, label]) => ({ value: id, label })),
  ]
  const results = RESULTS.filter(
    (o) => o.value === 'all' || rows.some((r) => resultOf(r) === o.value),
  )

  const shown = rows.filter(
    (r) =>
      (year === 'all' || r.date.startsWith(year)) &&
      (level === 'all' || r.level === level) &&
      (result === 'all' || resultOf(r) === result),
  )
  const totalPages = Math.max(1, Math.ceil(shown.length / pageSize))
  const visible = shown.slice((page - 1) * pageSize, page * pageSize)

  return (
    <>
      <Table className="tabular-nums">
        <TableHeader>
          <TableRow>
            <TableHead>Race</TableHead>
            <TableHead>
              <ColumnFilter label="Level" options={levels} value={level} onChange={setLevel} />
            </TableHead>
            <TableHead>
              <ColumnFilter label="Result" options={results} value={result} onChange={setResult} />
            </TableHead>
            <TableHead className="text-right">Votes</TableHead>
            {['% of votes cast', '% of registered', '% of residents'].map((label) => (
              <TableHead key={label} className={SHARE_HEAD}>
                {label}
              </TableHead>
            ))}
            <TableHead className="w-36">
              <ColumnFilter label="Year" options={years} value={year} onChange={setYear} />
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {visible.map((row) => (
            <TableRow key={`${row.type}-${row.id}`}>
              <TableCell className="min-w-48 whitespace-normal">
                <Link
                  href={row.href}
                  className={LINK}
                  aria-label={`Details of ${row.name}, ${longDate(row.date)}`}
                >
                  {row.name}
                </Link>
              </TableCell>
              <TableCell>
                {row.level && <Badge variant="secondary">{LEVEL_LABEL[row.level]}</Badge>}
              </TableCell>
              <TableCell className="whitespace-normal">
                <OutcomeCell row={row} />
              </TableCell>
              <TableCell className="text-right">
                {row.votes === null ? '–' : row.votes.toLocaleString('en-US')}
              </TableCell>
              <ShareCell value={row.ofVotes} />
              <ShareCell value={row.ofRegistered} />
              <ShareCell value={row.ofResidents} />
              <TableCell>{tableDate(row.date)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {shown.length === 0 && (
        <p role="status" className="text-sm">
          Nothing matches those filters.
        </p>
      )}
      <TablePagination
        total={shown.length}
        noun={shown.length === 1 ? 'result' : 'results'}
        page={page}
        totalPages={totalPages}
        onPageChange={(next) => setPaged({ filterKey, page: next })}
        pageSize={pageSize}
        pageSizes={PAGE_SIZES}
        onPageSizeChange={(size) => {
          setPageSize(size)
          setPaged({ filterKey, page: 1 })
        }}
      />
    </>
  )
}

function OutcomeCell({ row: { outcome } }: { row: ResultRow }) {
  switch (outcome.kind) {
    case 'question':
      return (
        <span className="flex flex-col items-start gap-1">
          <ResultChip passed={outcome.passed} />
          {outcome.needed && (
            <span className="text-sm text-muted-foreground">{outcome.needed}</span>
          )}
        </span>
      )
    case 'elected':
      return (
        <span className="font-semibold">
          <Check aria-label="Won" role="img" className="mr-1.5 inline size-4" />
          {outcome.names.join(', ')}
        </span>
      )
    case 'led':
      return (
        <span>
          {outcome.name}
          <span className="block text-sm text-muted-foreground">Led in Lebanon</span>
        </span>
      )
    case 'none':
      return '–'
  }
}

function ShareCell({ value }: { value: number | null }) {
  return <TableCell className="text-right">{value === null ? '–' : percent(value)}</TableCell>
}
