'use client'
import { useState } from 'react'
import { budgetsFileSchema } from '@project/ui/lib/schemas'
import { Tabs } from '@project/ui/components/ui/tabs'
import { Await, PageStatus } from '@/components/data-status'
import { mapData, useDataFile, type DataState } from '@/components/use-data-file'
import { DATA_FILES } from '@/lib/data'
import {
  basisOf,
  biggestChanges,
  departmentsFor,
  figureOf,
  topBars,
  totalChange,
  totalFor,
  yearLabel,
  type BudgetDepartment,
  type BudgetsFile,
  type Kind,
} from '@/lib/government/budget'
import { BiggestChanges } from './biggest-changes'
import { BudgetHero } from './budget-hero'
import { BudgetTable } from './budget-table'
import { DepartmentBars } from './department-bars'
import { PageHeader } from './page-header'
import { SourceNote } from '@/components/source-note'

const KINDS = [
  { id: 'spending', label: 'Spending' },
  { id: 'revenue', label: 'Revenue' },
]

export function BudgetView() {
  const file = useDataFile(DATA_FILES.budgets, { schema: budgetsFileSchema })
  const [fundCode, setFundCode] = useState<string | null>(null)
  const [kind, setKind] = useState<Kind>('spending')

  const data = file.status === 'ready' ? file.data : null
  const nothing = data !== null && (data.departments.length === 0 || data.funds.length === 0)
  // A file with nothing in it has no fund for pick() to read. No body renders then, so
  // loading only stands in for the type.
  const view: DataState<Picked> = nothing
    ? { status: 'loading' }
    : mapData(file, (budgets) => pick(budgets, fundCode, kind))

  return (
    <div className="flex flex-col gap-8">
      <PageStatus states={[file]} />
      <PageHeader
        title="City Budget"
        lede="The city's budget by department, from its budget books."
      />
      {nothing ? (
        <p>No budget figures are published yet.</p>
      ) : (
        <>
          <Await states={[view]} reserve="min-h-200">
            {([picked]) => (
              <Figures picked={picked} kind={kind} onFund={setFundCode} onKind={setKind} />
            )}
          </Await>
          {!(view.status === 'ready' && view.data.latest === undefined) && (
            <section aria-labelledby="table-heading" className="flex flex-col gap-4">
              <h2 id="table-heading" className="text-display-3">
                By Department
              </h2>
              <Await states={[view]} reserve="min-h-96">
                {([picked]) => (
                  <BudgetTable departments={picked.departments} years={picked.budgets.years} />
                )}
              </Await>
            </section>
          )}
          {view.status === 'ready' && <Sources picked={view.data} />}
        </>
      )}
    </div>
  )
}

type Picked = ReturnType<typeof pick>

// The fund and kind on show, and whether the budget has any lines for them.
function pick(data: BudgetsFile, fundCode: string | null, kind: Kind) {
  const fund = data.funds.find((f) => f.code === fundCode) ?? data.funds[0]
  const departments = departmentsFor(data, fund.code, kind)
  // The newest year on show, or none when there is nothing to draw.
  const latest = departments.length === 0 ? undefined : data.years.at(-1)
  return { budgets: data, fund, departments, latest }
}

function sourcesOf(data: BudgetsFile) {
  return data.sources.map((s) => ({ name: `City of Lebanon, ${s.label}`, href: s.url }))
}

function Sources({ picked: { budgets: data, departments } }: { picked: Picked }) {
  const anyAmended = departments.some((d) =>
    data.years.some((year) => figureOf(d, year)?.basis === 'amended'),
  )
  return (
    <SourceNote
      source={sourcesOf(data)}
      method={
        <>
          Department totals add up each book&apos;s line items, to the nearest dollar. Revenue and
          spending are kept apart.
          {anyAmended && " An amended year is the amended budget printed in the next year's book."}
        </>
      }
    />
  )
}

function Figures({
  picked: { budgets: data, fund, departments, latest },
  kind,
  onFund,
  onKind,
}: {
  picked: Picked
  kind: Kind
  onFund: (code: string) => void
  onKind: (kind: Kind) => void
}) {
  const previous = data.years.at(-2)
  const kindWord = kind === 'spending' ? 'spending' : 'revenue'

  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <div className="max-w-full overflow-x-auto">
          <Tabs
            variant="pill"
            value={fund.code}
            onChange={onFund}
            items={data.funds.map((f) => ({ id: f.code, label: f.name }))}
          />
        </div>
        <div className="max-w-full overflow-x-auto">
          <Tabs variant="pill" value={kind} onChange={(id) => onKind(id as Kind)} items={KINDS} />
        </div>
      </div>
      {latest === undefined ? (
        <p>This fund has no {kindWord} lines in the budget.</p>
      ) : (
        <>
          <BudgetHero
            label={`${fund.name} ${kindWord}, ${latest} ${basisOf(departments, latest)}`.trim()}
            total={totalFor(departments, latest)}
            change={previous === undefined ? null : totalChange(departments, previous, latest)}
            previousLabel={previous === undefined ? '' : yearLabel(departments, previous)}
            source={<SourceNote source={sourcesOf(data)} />}
          />
          <Charts
            departments={departments}
            fundName={fund.name}
            kindWord={kindWord}
            latest={latest}
            previous={previous}
          />
        </>
      )}
    </>
  )
}

function Charts({
  departments,
  fundName,
  kindWord,
  latest,
  previous,
}: {
  departments: BudgetDepartment[]
  fundName: string
  kindWord: string
  latest: number
  previous: number | undefined
}) {
  const titleWord = kindWord === 'spending' ? 'Spending' : 'Revenue'
  const bars = topBars(departments, latest)
  const { up, down } =
    previous === undefined ? { up: [], down: [] } : biggestChanges(departments, previous, latest)

  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      {bars.length === 0 ? (
        <p>{latest} is not added yet.</p>
      ) : (
        <DepartmentBars
          rows={bars}
          title={`${fundName} ${titleWord} by Department, ${yearLabel(departments, latest)}`}
        />
      )}
      {previous !== undefined && (
        <BiggestChanges
          up={up}
          down={down}
          fromLabel={yearLabel(departments, previous)}
          toLabel={yearLabel(departments, latest)}
        />
      )}
    </div>
  )
}
