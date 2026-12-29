import type * as z from 'zod/mini'
import type {
  budgetDepartmentSchema,
  budgetFigureSchema,
  budgetsFileSchema,
} from '@project/ui/lib/schemas'

export type BudgetsFile = z.infer<typeof budgetsFileSchema>
export type BudgetDepartment = z.infer<typeof budgetDepartmentSchema>
export type BudgetFigure = z.infer<typeof budgetFigureSchema>
export type Kind = BudgetDepartment['kind']

export const TOP_DEPARTMENTS = 10
export const BIGGEST_CHANGES = 3

export const figureOf = (department: BudgetDepartment, year: number): BudgetFigure | null =>
  department.amounts[String(year)] ?? null

// The rows of one fund and kind. Revenue and spending are never in the same list, so no total
// can add the two.
export function departmentsFor(
  file: BudgetsFile,
  fundCode: string,
  kind: Kind,
): BudgetDepartment[] {
  return file.departments.filter((d) => d.fund_code === fundCode && d.kind === kind)
}

const SMALL_WORDS = new Set(['and', 'of', 'the', 'for', 'to', 'in', 'on'])

// A heading printed in capitals, in title case. A heading the export already cased is kept.
export function displayName(department: BudgetDepartment): string {
  const name = department.name
  if (name !== name.toUpperCase()) return name
  return name
    .toLowerCase()
    .split(' ')
    .map((word, i) =>
      i > 0 && SMALL_WORDS.has(word) ? word : word.charAt(0).toUpperCase() + word.slice(1),
    )
    .join(' ')
}

// The sum of one year over rows of one kind, or null when no row has that year.
export function totalFor(departments: BudgetDepartment[], year: number): number | null {
  const figures = departments.map((d) => figureOf(d, year)).filter((f) => f !== null)
  if (figures.length === 0) return null
  return figures.reduce((sum, figure) => sum + figure.amount, 0)
}

export interface Change {
  dollars: number
  // Null when the earlier amount was 0, which has no percent.
  percent: number | null
}

// The change between two years, only when both are known.
export function changeBetween(
  department: BudgetDepartment,
  from: number,
  to: number,
): Change | null {
  const before = figureOf(department, from)
  const after = figureOf(department, to)
  if (!before || !after) return null
  return {
    dollars: after.amount - before.amount,
    percent: before.amount === 0 ? null : ((after.amount - before.amount) / before.amount) * 100,
  }
}

export function totalChange(
  departments: BudgetDepartment[],
  from: number,
  to: number,
): Change | null {
  const before = totalFor(departments, from)
  const after = totalFor(departments, to)
  if (before === null || after === null) return null
  return {
    dollars: after - before,
    percent: before === 0 ? null : ((after - before) / before) * 100,
  }
}

// "New" in `to`: it has an amount then, and none in `from`, a year the book did parse for others.
export function isNewIn(
  departments: BudgetDepartment[],
  department: BudgetDepartment,
  from: number,
  to: number,
) {
  return (
    figureOf(department, to) !== null &&
    figureOf(department, from) === null &&
    totalFor(departments, from) !== null
  )
}

export interface BarRow {
  name: string
  amount: number
}

// The biggest departments by one year, and the rest folded into one row.
export function topBars(departments: BudgetDepartment[], year: number): BarRow[] {
  const rows = departments
    .map((d) => ({ name: displayName(d), amount: figureOf(d, year)?.amount ?? null }))
    .filter((row): row is BarRow => row.amount !== null)
    .sort((a, b) => b.amount - a.amount)
  const top = rows.slice(0, TOP_DEPARTMENTS)
  const rest = rows.slice(TOP_DEPARTMENTS)
  if (rest.length === 0) return top
  return [...top, { name: 'Other departments', amount: rest.reduce((s, r) => s + r.amount, 0) }]
}

export interface Mover {
  name: string
  change: Change
}

// The biggest increases and the biggest decreases in dollars, so a small department's swing in
// percent never leads.
export function biggestChanges(departments: BudgetDepartment[], from: number, to: number) {
  const movers: Mover[] = departments.flatMap((d) => {
    const change = changeBetween(d, from, to)
    return change && change.dollars !== 0 ? [{ name: displayName(d), change }] : []
  })
  const up = movers
    .filter((m) => m.change.dollars > 0)
    .sort((a, b) => b.change.dollars - a.change.dollars)
    .slice(0, BIGGEST_CHANGES)
  const down = movers
    .filter((m) => m.change.dollars < 0)
    .sort((a, b) => a.change.dollars - b.change.dollars)
    .slice(0, BIGGEST_CHANGES)
  return { up, down }
}

// "approved" or "amended", from the first figure the year has.
export function basisOf(departments: BudgetDepartment[], year: number): string {
  return departments.map((d) => figureOf(d, year)).find((f) => f !== null)?.basis ?? ''
}

// "2025 (amended)" when any figure in that year is an amended one.
export function yearLabel(departments: BudgetDepartment[], year: number): string {
  const amended = departments.some((d) => figureOf(d, year)?.basis === 'amended')
  return amended ? `${year} (amended)` : String(year)
}

export const dollars = (value: number): string =>
  `${value < 0 ? '-' : ''}$${Math.round(Math.abs(value)).toLocaleString('en-US')}`

export const signedDollars = (value: number): string =>
  `${value < 0 ? '-' : '+'}$${Math.round(Math.abs(value)).toLocaleString('en-US')}`

export const signedPercent = (value: number): string =>
  `${value < 0 ? '-' : '+'}${Math.abs(value).toFixed(1)}%`

export function describeChange(change: Change): string {
  const money = signedDollars(change.dollars)
  return change.percent === null ? money : `${money} (${signedPercent(change.percent)})`
}
