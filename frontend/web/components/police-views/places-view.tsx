'use client'
import { useMemo } from 'react'
import { TypeLabel } from '@/components/police-map/labels'
import { nameOf, streetOf } from '@/lib/police-map/format'
import { pinName } from '@/lib/police-map/map-style'
import type { Activity } from '@/lib/police-views/activity'
import { tally, topOf, type Tally } from '@/lib/police-views/counts'
import { PLACE_NOUN, type Filters } from '@/lib/police-views/filters'
import type { WeekRange } from '@/lib/police-views/findings'
import type { Address } from '@/lib/types'
import { HourStrip } from './hour-strip'
import { WeekBars } from './week-bars'

interface Props {
  addresses: Address[]
  activity: Activity
  // The place lens, from the page, so the count line and the cards agree.
  kept: Uint8Array
  filters: Filters
  // The weeks the date range covers.
  range: WeekRange
  onShow: (id: string) => void
}

const SHOWN = 60

export function PlacesView({ addresses, activity, kept, filters, range, onShow }: Props) {
  const places = useMemo(() => tally(activity, kept, (i) => activity.pin[i]), [activity, kept])

  const ranked = [...places].sort(([a, ta], [b, tb]) => tb.n - ta.n || a - b).slice(0, SHOWN)
  // One shared scale. A quiet card is drawn on half of it, so its bars are not specks.
  const weekMax = Math.max(1, ...ranked.flatMap(([, t]) => t.weeks.slice(range.first)))

  return (
    <section aria-labelledby="places-heading">
      <div className="mb-3.5">
        <h2 id="places-heading" className="text-display-3">
          Places with the most incidents and alarms
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Incidents at the place, whoever started them, and every alarm, false or not. Leaves out
          traffic stops, patrols and checks, paperwork, and the police station.
        </p>
      </div>

      {ranked.length === 0 ? (
        <p className="text-muted-foreground">
          No incidents or alarms match these filters. Try a wider date range.
        </p>
      ) : (
        <ol className="grid grid-cols-1 gap-3 sm:grid-cols-[repeat(auto-fill,minmax(270px,1fr))]">
          {ranked.map(([pin, t], index) => (
            <li key={pin} className="grid">
              <PlaceTile
                rank={index + 1}
                address={addresses[pin]}
                tally={t}
                showNight={filters.time === 'all'}
                weekMax={weekMax}
                range={range}
                since={activity.since}
                types={activity.types}
                onShow={onShow}
              />
            </li>
          ))}
        </ol>
      )}
      <p className="mt-3.5 text-sm text-muted-foreground">
        Night is 7pm to 7am. Striped weeks are missing some logs. The station is left out because
        reports taken there are logged at the station, not where they happened.
      </p>
    </section>
  )
}

function PlaceTile({
  rank,
  address,
  tally: t,
  showNight,
  weekMax,
  range,
  since,
  types,
  onShow,
}: {
  rank: number
  address: Address
  tally: Tally
  showNight: boolean
  weekMax: number
  range: WeekRange
  since: string
  types: (string | null)[]
  onShow: (id: string) => void
}) {
  const name = pinName(address)
  const [top] = topOf(t.types, 1)
  return (
    <article className="flex flex-col rounded-lg border border-border bg-card p-4 shadow-md">
      <div className="flex items-baseline justify-between">
        <span className="font-mono text-xs text-muted-foreground">#{rank}</span>
        <b
          className="text-display-3 tabular-nums leading-none"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          {t.n.toLocaleString('en-US')}
        </b>
      </div>
      <h3 className="mt-2 font-semibold leading-tight">{nameOf(name)}</h3>
      <div className="min-h-5 text-sm text-muted-foreground">{streetOf(name)}</div>
      <WeekBars
        weeks={t.weeks.slice(range.first)}
        first={range.first}
        max={weekMax}
        flags={range.flags}
        since={since}
        noun={PLACE_NOUN}
      />
      <HourStrip hours={t.hours} compact />
      <div className="mt-2.5 grid gap-0.5 text-sm text-muted-foreground">
        {showNight && (
          <span>
            <b className="font-medium text-foreground">{Math.round((100 * t.night) / t.n)}%</b> at
            night
          </span>
        )}
        {top && (
          <span>
            Most common:{' '}
            <b className="font-medium text-foreground">
              <TypeLabel type={types[top[0]]} />
            </b>
          </span>
        )}
      </div>
      <button
        type="button"
        onClick={() => onShow(address.id)}
        className="mt-2.5 self-start text-sm font-medium text-primary hover:underline"
      >
        Show on the map →
      </button>
    </article>
  )
}
