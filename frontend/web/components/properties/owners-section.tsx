import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { Section } from '@/components/properties/section'
import { ASSESSOR } from '@/components/properties/sources'
import { percent } from '@/lib/elections/turnout'
import type { OwnerRow, PropertiesSummary } from '@/lib/properties/types'
import { Await } from '@/components/data-status'
import type { DataState } from '@/components/use-data-file'

const KIND: Record<OwnerRow['kind'], string> = {
  company: 'Company',
  institution: 'Institution',
  government: 'Government',
}

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="rounded-xl border border-border bg-card p-4.5 shadow-md">
      <p className="text-display-3 tabular-nums">{value}</p>
      <p className="mt-1 text-sm text-muted-foreground">{label}</p>
    </div>
  )
}

// Aggregates only. A person's parcels are never listed here.
export function OwnersSection({ summary }: { summary: DataState<PropertiesSummary> }) {
  return (
    <Section
      id="owners"
      title="Who Owns Lebanon"
      source={ASSESSOR}
      aboutNote="Owners are as the assessor lists them. A company is an owner whose name marks it as one, and a family trust is not counted as a company. The table lists companies, institutions and government only. A mailing address is placed by its ZIP code, and no street or town is published."
    >
      <Await states={[summary]} reserve="min-h-150">
        {([figures]) => <Figures summary={figures} />}
      </Await>
    </Section>
  )
}

function Figures({ summary }: { summary: PropertiesSummary }) {
  const { owners } = summary
  const total = owners.mailing.in_town + owners.mailing.elsewhere
  const inTown = total > 0 ? owners.mailing.in_town / total : 0
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat value={percent(owners.company_share)} label="of parcels are owned by a company" />
        {owners.multi_family_company_share !== null && (
          <Stat
            value={percent(owners.multi_family_company_share)}
            label="of multi-family parcels are owned by a company"
          />
        )}
        <Stat
          value={owners.owners_with_5_plus.toLocaleString('en-US')}
          label="owners hold 5 or more parcels"
        />
      </div>
      {total > 0 && (
        <div>
          <p className="mb-1.5 text-sm font-medium">Where owners get their mail</p>
          <div
            role="img"
            aria-label={`${percent(inTown)} in Lebanon, ${percent(1 - inTown)} elsewhere`}
            className="flex h-7 overflow-hidden rounded-md"
          >
            <div className="bg-chart-1" style={{ width: `${inTown * 100}%` }} />
            <div className="bg-chart-3" style={{ width: `${(1 - inTown) * 100}%` }} />
          </div>
          <p className="mt-1.5 text-sm text-muted-foreground">
            {percent(inTown)} in Lebanon, {percent(1 - inTown)} elsewhere
          </p>
        </div>
      )}
      <Table className="tabular-nums">
        <TableHeader>
          <TableRow>
            <TableHead>Largest owners</TableHead>
            <TableHead>Kind</TableHead>
            <TableHead className="text-right">Parcels</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {owners.largest.map((owner) => (
            <TableRow key={owner.name}>
              <TableCell>{owner.name}</TableCell>
              <TableCell>{KIND[owner.kind]}</TableCell>
              <TableCell className="text-right">{owner.parcels.toLocaleString('en-US')}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </>
  )
}
