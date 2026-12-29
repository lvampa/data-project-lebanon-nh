import Link from 'next/link'
import { ValueHistory } from '@/components/properties/value-history'
import { ParcelTile } from '@/components/properties/parcel-tile'
import {
  BoardSection,
  FloodSection,
  ParcelSection,
  PermitsSection,
  ZoningSection,
} from '@/components/properties/parcel-stubs'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { longDate } from '@/lib/elections/turnout'
import { latestRate, money, taxEstimate, typeLabel } from '@/lib/properties/format'
import type { ParcelDetail, PropertiesSummary, Sale, ZonesFile } from '@/lib/properties/types'

const LINK = 'font-medium text-primary underline underline-offset-4 hover:no-underline'

const monthYear = (date: string) =>
  new Date(date + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', year: 'numeric' })

// Under $100 is a transfer between owners, not a sale.
const isSale = (sale: Sale) => sale.price !== null && sale.price >= 100

function lastSale(sales: Sale[]): Sale | undefined {
  return sales.filter(isSale).sort((a, b) => b.date.localeCompare(a.date))[0]
}

function facts(parcel: ParcelDetail): string[] {
  const parts: (string | null)[] = [
    parcel.acres === null ? null : `${parcel.acres} acres`,
    parcel.building_sqft === null ? null : `${parcel.building_sqft.toLocaleString('en-US')} sq ft`,
    parcel.bedrooms === null ? null : `${parcel.bedrooms} bed`,
    parcel.bathrooms === null ? null : `${parcel.bathrooms} bath`,
  ]
  return parts.filter((part): part is string => part !== null)
}

function Tiles({ parcel, summary }: { parcel: ParcelDetail; summary: PropertiesSummary | null }) {
  const rate = summary ? latestRate(summary.tax_rates) : undefined
  const sale = lastSale(parcel.sales)
  const { land, building, total, year } = parcel.assessed
  const split =
    land !== null && building !== null
      ? `land ${money(land)} / building ${money(building)}`
      : undefined
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      <ParcelTile label={`Assessed ${year}`} value={money(total)} note={split} />
      {rate && (
        <ParcelTile label={`Est. Tax ${rate.year}`} value={money(taxEstimate(total, rate.total))} />
      )}
      {sale && (
        <ParcelTile label="Last Sale" value={money(sale.price!)} note={monthYear(sale.date)} />
      )}
      {parcel.year_built !== null && <ParcelTile label="Built" value={String(parcel.year_built)} />}
    </div>
  )
}

// Where the owner's mail goes, as far as the ZIP code says: no street and no town.
function mailingText({ in_town, state }: NonNullable<ParcelDetail['mailing']>): string {
  if (in_town) return 'in Lebanon'
  if (state === null) return 'outside Lebanon'
  if (state === 'NH') return 'elsewhere in NH'
  return `out of state (${state})`
}

function Owner({ parcel }: { parcel: ParcelDetail }) {
  const company = parcel.owner_company
  if (!parcel.owner && !company) return null
  const mailing = parcel.mailing ? mailingText(parcel.mailing) : null
  return (
    <ParcelSection title="Owner" stub={company?.stub === true}>
      {parcel.owner && (
        <p>
          {parcel.owner}
          {parcel.co_owner && `, ${parcel.co_owner}`}
        </p>
      )}
      {mailing && <p className="text-sm text-muted-foreground">Mailing address: {mailing}</p>}
      {company && (
        <p className="text-sm">
          {company.name}. {company.status}
          {company.formed && `, formed ${company.formed.slice(0, 4)}`}.{' '}
          <a href={company.state_record_url} className={LINK}>
            State record
          </a>
        </p>
      )}
    </ParcelSection>
  )
}

function Sales({ sales }: { sales: Sale[] }) {
  return (
    <ParcelSection title="Sales">
      {sales.length === 0 ? (
        <p className="text-sm">No sales on record.</p>
      ) : (
        <Table className="tabular-nums">
          <TableHeader>
            <TableRow>
              <TableHead>Date</TableHead>
              <TableHead className="text-right">Price</TableHead>
              <TableHead>Deed</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {[...sales]
              .sort((a, b) => b.date.localeCompare(a.date))
              .map((sale, i) => (
                <TableRow key={i}>
                  <TableCell>{sale.date}</TableCell>
                  <TableCell className="text-right">
                    {isSale(sale) ? (
                      money(sale.price!)
                    ) : (
                      <span className="text-muted-foreground">Transfer, no sale price</span>
                    )}
                  </TableCell>
                  <TableCell>{sale.deed}</TableCell>
                </TableRow>
              ))}
          </TableBody>
        </Table>
      )}
    </ParcelSection>
  )
}

// One parcel, from its file. A figure the parcel does not have is left out, not shown as a dash.
// The link back and the parcel's ID, shared with the waiting page. The ID is in the query, so
// it shows before the file arrives.
export function ParcelTop({ id }: { id?: string }) {
  return (
    <>
      <Link href="/properties" className={LINK}>
        ← All properties
      </Link>
      {/* The built page has no ID yet, and holds the line so nothing below it moves. */}
      <p className="eyebrow mt-4 font-mono">{id ? `Parcel ${id}` : '\u00a0'}</p>
    </>
  )
}

export function ParcelPage({
  parcel,
  summary,
  zones,
}: {
  parcel: ParcelDetail
  summary: PropertiesSummary | null
  zones: ZonesFile | null
}) {
  const subline = [
    typeLabel(parcel.land_use),
    parcel.zone && `${parcel.zone} zone`,
    parcel.neighborhood && `Neighborhood ${parcel.neighborhood}`,
  ].filter(Boolean)
  const details = facts(parcel)
  const revalued =
    summary && parcel.value_history.some((row) => row.year === summary.revaluation_year)
  return (
    <div className="flex flex-col gap-8">
      <header>
        <ParcelTop id={parcel.mblu} />
        <h1 className="mt-1.5 text-display-2">{parcel.location}</h1>
        {subline.length > 0 && <p className="mt-2 text-muted-foreground">{subline.join(' · ')}</p>}
      </header>
      <Tiles parcel={parcel} summary={summary} />
      <Owner parcel={parcel} />
      {parcel.value_history.length > 0 && (
        <ParcelSection title="Assessment History">
          <ValueHistory history={parcel.value_history} />
          {revalued && (
            <p className="text-sm text-muted-foreground">
              Lebanon revalued every property in {summary.revaluation_year}.
            </p>
          )}
        </ParcelSection>
      )}
      <Sales sales={parcel.sales} />
      {(details.length > 0 || parcel.features.length > 0) && (
        <ParcelSection title="Land and Building">
          {details.length > 0 && <p>{details.join(' · ')}</p>}
          {parcel.features.length > 0 && (
            <p className="text-sm text-muted-foreground">{parcel.features.join(', ')}</p>
          )}
        </ParcelSection>
      )}
      {parcel.permits && <PermitsSection block={parcel.permits} />}
      {parcel.zone && <ZoningSection code={parcel.zone} zones={zones} />}
      {parcel.flood && <FloodSection block={parcel.flood} />}
      {parcel.board_mentions && <BoardSection block={parcel.board_mentions} />}
      <footer className="flex flex-col gap-1 border-t border-border pt-4 text-sm text-muted-foreground">
        <p>
          From the city assessor&apos;s database, read on {longDate(parcel.read_on)}.
          {parcel.record_url && (
            <>
              {' '}
              <a href={parcel.record_url} className={LINK}>
                City assessor record
              </a>
            </>
          )}
        </p>
        <p>
          See something wrong? Assessments are set by the city.{' '}
          <Link href="/data-removal" className={LINK}>
            Ask for a change
          </Link>
        </p>
      </footer>
    </div>
  )
}
