import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import {
  changeBetween,
  describeChange,
  displayName,
  figureOf,
  isNewIn,
  yearLabel,
  type BudgetDepartment,
} from '@/lib/government/budget'
import { Panel } from '@/components/panel'
import { dollars } from '@/lib/format'

const NOT_ADDED = 'Not added yet'

interface Props {
  departments: BudgetDepartment[]
  years: number[]
}

function amountText(department: BudgetDepartment, year: number): string {
  const figure = figureOf(department, year)
  return figure === null ? NOT_ADDED : dollars(figure.amount)
}

// The change from the year before the latest to the latest, or why there is none.
function changeText(
  departments: BudgetDepartment[],
  department: BudgetDepartment,
  years: number[],
) {
  const [from, to] = [years.at(-2), years.at(-1)]
  if (from === undefined || to === undefined) return NOT_ADDED
  const change = changeBetween(department, from, to)
  if (change) return describeChange(change)
  return isNewIn(departments, department, from, to) ? 'New' : NOT_ADDED
}

// A table from the `sm` width up. Below it, a card for each department with the latest two
// years and the change, and the older years behind "Show all years".
export function BudgetTable({ departments, years }: Props) {
  const latest = years.at(-1)
  const previous = years.at(-2)
  const older = years.slice(0, -2)
  const sorted = [...departments].sort((a, b) => displayName(a).localeCompare(displayName(b)))

  return (
    <>
      <div className="hidden sm:block">
        <Table aria-label="Budget by department" className="tabular-nums">
          <TableHeader>
            <TableRow>
              <TableHead>Department</TableHead>
              {years.map((year) => (
                <TableHead key={year} className="text-right">
                  {yearLabel(departments, year)}
                </TableHead>
              ))}
              <TableHead className="text-right">Change</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sorted.map((department) => (
              <TableRow key={department.printed_name}>
                <TableCell className="font-medium">{displayName(department)}</TableCell>
                {years.map((year) => (
                  <TableCell key={year} className="text-right">
                    {amountText(department, year)}
                  </TableCell>
                ))}
                <TableCell className="text-right">
                  {changeText(departments, department, years)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul aria-label="Budget cards" className="m-0 flex list-none flex-col gap-3 p-0 sm:hidden">
        {sorted.map((department) => (
          <Panel as="li" key={department.printed_name} className="flex flex-col gap-1 p-4 text-sm">
            <p className="text-base font-medium">{displayName(department)}</p>
            {latest !== undefined && (
              <YearLine
                label={yearLabel(departments, latest)}
                text={amountText(department, latest)}
              />
            )}
            {previous !== undefined && (
              <YearLine
                label={yearLabel(departments, previous)}
                text={amountText(department, previous)}
              />
            )}
            <YearLine label="Change" text={changeText(departments, department, years)} />
            {older.length > 0 && (
              <details className="mt-1">
                <summary className="min-h-11 cursor-pointer py-2.5 font-medium text-primary">
                  Show all years
                </summary>
                {older.map((year) => (
                  <YearLine
                    key={year}
                    label={yearLabel(departments, year)}
                    text={amountText(department, year)}
                  />
                ))}
              </details>
            )}
          </Panel>
        ))}
      </ul>
    </>
  )
}

function YearLine({ label, text }: { label: string; text: string }) {
  return (
    <p className="flex justify-between gap-3 tabular-nums">
      <span className="text-muted-foreground">{label}</span>
      <span>{text}</span>
    </p>
  )
}
