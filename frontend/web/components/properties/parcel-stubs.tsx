import type { ReactNode } from 'react'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@project/ui/components/ui/table'
import { SampleBadge } from '@/components/properties/sample-badge'
import { money } from '@/lib/properties/format'
import type { ParcelDetail, ZonesFile } from '@/lib/properties/types'

const LINK = 'font-medium text-primary underline underline-offset-4 hover:no-underline'

// A section whose data may still be a placeholder. It says so whenever the block is a stub.
export function ParcelSection({
  title,
  stub = false,
  children,
}: {
  title: string
  stub?: boolean
  children: ReactNode
}) {
  return (
    <section className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2.5">
        <h2 className="text-display-3">{title}</h2>
        {stub && <SampleBadge />}
      </div>
      {children}
    </section>
  )
}

export function PermitsSection({ block }: { block: NonNullable<ParcelDetail['permits']> }) {
  return (
    <ParcelSection title="Permits" stub={block.stub}>
      {block.rows.length === 0 ? (
        <p className="text-sm">No permits on file since 2015.</p>
      ) : (
        <Table className="tabular-nums">
          <TableHeader>
            <TableRow>
              <TableHead>Date</TableHead>
              <TableHead>Permit</TableHead>
              <TableHead className="text-right">Value</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {block.rows.map((permit) => (
              <TableRow key={permit.permit_number}>
                <TableCell>{permit.issued ?? permit.applied}</TableCell>
                <TableCell>
                  {permit.type}, {permit.description}
                </TableCell>
                <TableCell className="text-right">
                  {permit.value === null ? null : money(permit.value)}
                </TableCell>
                <TableCell>{permit.issued ? 'Issued' : 'Applied'}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </ParcelSection>
  )
}

export function ZoningSection({ code, zones }: { code: string; zones: ZonesFile | null }) {
  const zone = zones?.zones.find((z) => z.code === code)
  return (
    <ParcelSection title="Zoning" stub={zones?.stub === true && zone !== undefined}>
      <p>
        <b>{code}</b>
        {zone && `: ${zone.name}.`}
      </p>
      {zone && (
        <p className="max-w-prose text-sm text-muted-foreground">
          {zone.summary}{' '}
          <a href={zone.ordinance_url} className={LINK}>
            What this zone allows
          </a>
        </p>
      )}
    </ParcelSection>
  )
}

export function FloodSection({ block }: { block: NonNullable<ParcelDetail['flood']> }) {
  return (
    <ParcelSection title="Flood zone" stub={block.stub}>
      <p>
        {block.in_sfha
          ? `Part of this lot is in a mapped flood hazard area (Zone ${block.zones.join(', ')}).`
          : 'Not in a mapped flood hazard area.'}
      </p>
      <p className="text-sm text-muted-foreground">This is not a flood insurance determination.</p>
    </ParcelSection>
  )
}

export function BoardSection({ block }: { block: NonNullable<ParcelDetail['board_mentions']> }) {
  if (block.rows.length === 0) return null
  return (
    <ParcelSection title="Before the boards" stub={block.stub}>
      <ul className="flex flex-col gap-1 text-sm">
        {block.rows.map((mention) => (
          <li key={mention.url}>
            <span className="tabular-nums text-muted-foreground">{mention.date}</span>{' '}
            {mention.board}, {mention.kind}:{' '}
            <a href={mention.url} className={LINK}>
              {mention.title}
            </a>
          </li>
        ))}
      </ul>
    </ParcelSection>
  )
}
