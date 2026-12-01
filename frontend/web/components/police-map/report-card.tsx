'use client'
import { useState } from 'react'
import { HowWeCount } from '@/components/police-map/how-we-count'
import { CallRow } from '@/components/police-map/call-row'
import { FilteredSection, type FilteredCard } from '@/components/police-map/filtered-section'
import { OutcomeLabel, TypeLabel } from '@/components/police-map/labels'
import type { DataState } from '@/components/use-data-file'
import { categoriesFor } from '@/lib/police-map/categories'
import { remainder } from '@/lib/police-map/card'
import { isApproximatePlace, streetTotal } from '@/lib/police-map/approximate'
import {
  approximateLine,
  nameOf,
  nearbyTrafficLine,
  onStreetHeading,
  streetBreakdown,
  streetItselfLine,
  streetOf,
} from '@/lib/police-map/format'
import { isTrafficOnly, pinName } from '@/lib/police-map/map-style'
import { rankLine } from '@/lib/police-map/rank'
import { PLACE_NOUN } from '@/lib/police-views/filters'
import { STATION_ID, placeTotalOf } from '@/lib/police-views/select'
import type { Address, PlaceCard } from '@/lib/types'

interface Props {
  address: Address
  // The street an approximate place is somewhere on, for the line under its name.
  streetLabel: string | null
  // The approximate places listed on this street's card, busiest first.
  onStreet: Address[]
  onChoose: (id: string) => void
  state: DataState<PlaceCard>
  // The call count of every pin of this kind, for the rank.
  counts: number[]
  year: string
  since: string
  onClose: () => void
  // Set while filters are on: the count above is the filtered one, and the card says so.
  filtered?: FilteredCard | null
}

const SECTION_HEADING =
  'mb-2 mt-6 font-mono text-xs font-medium uppercase tracking-widest text-muted-foreground'
const ROW = 'flex justify-between gap-3 border-b border-border py-2 text-sm'
const ROW_VALUE = 'font-mono text-sm text-muted-foreground'

export function ReportCard({
  address,
  streetLabel,
  onStreet,
  onChoose,
  state,
  counts,
  year,
  since,
  onClose,
  filtered = null,
}: Props) {
  const road = address.kind === 'road'
  // A place whose own entries are all traffic: its card leads with that traffic, which now
  // counts on its street. `traffic_count` keeps only what did not fold, so read nearby_traffic.
  const trafficOnly =
    isTrafficOnly(address) || (!road && address.count === 0 && address.nearby_traffic > 0)
  const total = streetTotal(address, onStreet)
  // A place leads with the number its Places card shows: the incidents there and every alarm,
  // from the entries while filters are on and from the card's own counts otherwise. A street,
  // the station and a single kind keep the entries they count.
  const countsPlaceTotal = !road && !trafficOnly && address.id !== STATION_ID
  const placeTotal = !countsPlaceTotal
    ? null
    : filtered
      ? (filtered.summaryOf(address.id)?.placeTotal ?? null)
      : state.status === 'ready'
        ? placeTotalOf(state.data.categories)
        : null
  const waitingForPlaceTotal = countsPlaceTotal && !filtered && state.status === 'loading'
  const name = pinName(address)
  const street = streetOf(name)
  const subtitle = isApproximatePlace(address)
    ? approximateLine(streetLabel)
    : (street ?? 'Highlighted on the map')

  return (
    <div>
      {/* 1. What this is */}
      <CardBar label={`${road ? 'Street' : 'Place'} · ${year}`} onClose={onClose} />
      <h2 className="text-display-3 mb-0.5 mt-1.5">{nameOf(name)}</h2>
      <div className="text-muted-foreground">{subtitle}</div>

      {/* 2. How many, and how that compares */}
      {!waitingForPlaceTotal && (
        <div className="mt-4 flex items-baseline gap-2.5">
          <b className="text-display-2 tabular-nums" style={{ fontFamily: 'var(--font-display)' }}>
            {(placeTotal ?? (trafficOnly ? address.nearby_traffic : total)).toLocaleString('en-US')}
          </b>
          <span className="text-muted-foreground">
            {trafficOnly
              ? 'traffic stops and calls nearby'
              : road
                ? `${filtered?.noun ?? 'log entries'} on this street`
                : placeTotal !== null
                  ? `${PLACE_NOUN} here`
                  : `${filtered?.noun ?? 'log entries'} here`}
          </span>
        </div>
      )}
      {!trafficOnly && onStreet.length > 0 && (
        <a
          href="#on-this-street"
          className="mt-1 block text-sm text-muted-foreground hover:text-primary"
        >
          {streetBreakdown(address.count, onStreet)} ↓
        </a>
      )}
      {/* A rank against filtered counts would compare unlike things, so it is left out. A place
          has no rank, since its headline is not the entry count the rank compares. */}
      {road && !trafficOnly && !filtered && (
        <div className="mt-1.5 text-sm text-muted-foreground">
          {rankLine(total, counts, address.kind)}
        </div>
      )}
      {filtered && (
        <FilteredSection
          name={nameOf(name)}
          summary={filtered.summaryOf(address.id)}
          onClear={filtered.onClear}
        />
      )}

      {state.status === 'loading' && (
        <p className="mt-6 text-sm text-muted-foreground">Loading the details…</p>
      )}
      {state.status === 'error' && (
        <div className="mt-6 rounded-lg border border-border bg-muted p-3 text-sm">
          <p>The details for this place did not load.</p>
          <button
            type="button"
            onClick={state.retry}
            className="mt-2 font-medium text-primary underline underline-offset-4"
          >
            Try again
          </button>
        </div>
      )}
      {state.status === 'ready' && (
        <CardDetails address={address} card={state.data} street={street} onStreet={onStreet} />
      )}

      {/* 7. Method */}
      {onStreet.length > 0 && (
        <OnThisStreet
          street={nameOf(name)}
          places={onStreet}
          onChoose={onChoose}
          filtered={filtered !== null}
        />
      )}

      <HowWeCount since={since} />
    </div>
  )
}

const LISTED_AT_FIRST = 10

// The places that have no spot of their own and are somewhere on this street.
function OnThisStreet({
  street,
  places,
  onChoose,
  filtered,
}: {
  street: string
  places: Address[]
  onChoose: (id: string) => void
  // The places' counts follow the filters, unlike the whole-year lists above them.
  filtered: boolean
}) {
  const [first, rest] = [places.slice(0, LISTED_AT_FIRST), places.slice(LISTED_AT_FIRST)]
  const row = (place: Address) => (
    <li key={place.id} className="border-b border-border">
      <button
        type="button"
        onClick={() => onChoose(place.id)}
        className="flex w-full justify-between gap-3 py-2 text-left text-sm hover:text-primary"
      >
        <span>{nameOf(pinName(place))}</span>
        <span className={ROW_VALUE}>{place.count.toLocaleString('en-US')}</span>
      </button>
    </li>
  )
  return (
    <section>
      <h3 id="on-this-street" className={SECTION_HEADING}>
        {onStreetHeading(street)}
        {filtered && ' · with your filters'}
      </h3>
      <ul>{first.map(row)}</ul>
      {rest.length > 0 && (
        <details>
          <summary className="cursor-pointer py-2 text-sm font-medium text-primary">
            Show {rest.length} more
          </summary>
          <ul>{rest.map(row)}</ul>
        </details>
      )}
    </section>
  )
}

function OtherRow({ n }: { n: number }) {
  return (
    <div className={ROW}>
      <span>Other</span>
      <span className={ROW_VALUE}>{n.toLocaleString('en-US')}</span>
    </div>
  )
}

function CardBar({ label, onClose }: { label: string; onClose: () => void }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    await navigator.clipboard?.writeText(window.location.href)
    setCopied(true)
  }
  return (
    <div className="flex items-center justify-between gap-2">
      <div className="eyebrow">{label}</div>
      <div className="flex gap-1">
        <button
          type="button"
          onClick={copy}
          className="h-7 rounded-md border border-border bg-card px-2.5 text-xs font-medium text-muted-foreground hover:bg-secondary hover:text-foreground"
        >
          {copied ? 'Link copied' : 'Share'}
        </button>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close and go back to the town summary"
          className="h-7 w-7 rounded-md border border-border bg-card text-lg leading-none text-muted-foreground hover:bg-secondary hover:text-foreground"
        >
          ×
        </button>
      </div>
    </div>
  )
}

function CardDetails({
  address,
  card,
  street,
  onStreet,
}: {
  address: Address
  card: PlaceCard
  street: string | null
  onStreet: Address[]
}) {
  const road = address.kind === 'road'
  const kinds = categoriesFor(address.kind, card.categories)
  // A place lists the incidents at the place, and a street lists every call. The card's own
  // count, not a filtered one, since these lists are the whole year's.
  const otherTypes = remainder(card.types, road ? card.count : card.categories.premises)
  const otherOutcomes = remainder(
    card.outcomes,
    road ? card.count : card.categories.premises + card.categories.alarms,
  )
  return (
    <>
      {/* The lists below cover the street itself; its places have their own list further down. */}
      {road && onStreet.length > 0 && (
        <p className="mt-6 text-sm text-muted-foreground">{streetItselfLine(card.count)}</p>
      )}
      {/* 3. What kinds of calls */}
      <div className="my-4 flex h-2.5 gap-0.5" role="img" aria-label="Calls by kind">
        {kinds.map((kind) => (
          <div
            key={kind.key}
            className="rounded"
            style={{ flex: card.categories[kind.key], background: kind.color }}
            title={`${kind.label}: ${card.categories[kind.key]}`}
          />
        ))}
      </div>
      {kinds.map((kind) => (
        <div key={kind.key} className={ROW}>
          <span>
            <span
              className="mr-2 inline-block h-2.5 w-2.5 rounded-sm align-middle"
              style={{ background: kind.color }}
            />
            {kind.label}
          </span>
          <span className={ROW_VALUE}>{card.categories[kind.key]}</span>
        </div>
      ))}
      {!road && address.count > 0 && address.nearby_traffic > 0 && (
        <p className="mt-3 border-l-4 border-highlight pl-3 text-sm text-muted-foreground">
          {nearbyTrafficLine(address.nearby_traffic, street, address.traffic_count === 0)}
        </p>
      )}

      {/* 4. What happened */}
      {card.types.length > 0 && (
        <h3 className={SECTION_HEADING}>
          {road ? 'What the calls were' : 'Most common incidents'}
        </h3>
      )}
      {card.types.map(([type, n]) => (
        <div key={type} className={ROW}>
          <span>
            <TypeLabel type={type} />
          </span>
          <span className={ROW_VALUE}>{n}</span>
        </div>
      ))}
      {card.types.length > 0 && otherTypes > 0 && <OtherRow n={otherTypes} />}

      {/* 5. How it ended */}
      {card.outcomes.length > 0 && <h3 className={SECTION_HEADING}>How they ended</h3>}
      {card.outcomes.map(([disposition, n]) => (
        <div key={disposition} className={ROW}>
          <span>
            <OutcomeLabel disposition={disposition} />
          </span>
          <span className={ROW_VALUE}>{n}</span>
        </div>
      ))}
      {card.outcomes.length > 0 && otherOutcomes > 0 && <OtherRow n={otherOutcomes} />}

      {/* 6. The record itself */}
      {card.calls.length > 0 && (
        <>
          <h3 className={SECTION_HEADING}>Latest entries</h3>
          <ol>
            {card.calls.map((call) => (
              <CallRow key={call.case_number} call={call} />
            ))}
          </ol>
        </>
      )}
    </>
  )
}
