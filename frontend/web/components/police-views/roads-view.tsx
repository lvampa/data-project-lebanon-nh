'use client'
import { useMemo } from 'react'
import type { Activity } from '@/lib/police-views/activity'
import { cardGroupOf, tally } from '@/lib/police-views/counts'
import type { WeekRange } from '@/lib/police-views/findings'
import { buildRoads, type Road } from '@/lib/police-views/roads'
import type { Address } from '@/lib/types'
import { WeekBars } from './week-bars'

interface Props {
  // The addresses with the counts the filters keep, as the map shows them.
  addresses: Address[]
  activity: Activity
  kept: Uint8Array
  // The weeks the date range covers.
  range: WeekRange
  onShow: (id: string) => void
}

const SHOWN = 60

export function RoadsView({ addresses, activity, kept, range, onShow }: Props) {
  const roads = useMemo(() => {
    // A street's weeks include the places listed on it, as its number does.
    const cards = tally(activity, kept, cardGroupOf(activity, addresses))
    return buildRoads(addresses, new Map([...cards].map(([pin, t]) => [pin, t.weeks])))
  }, [addresses, activity, kept])
  const shown = roads.slice(0, SHOWN)
  // One scale for every card, so the bars compare across cards.
  const weekMax = Math.max(1, ...shown.flatMap((road) => road.weeks.slice(range.first)))

  return (
    <section aria-labelledby="roads-heading">
      <div className="mb-3.5">
        <h2 id="roads-heading" className="text-display-3">
          Roads with the most activity
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">
          The number counts the entries on the road, the places listed on it and its crossings. The
          crossings show on the map.
        </p>
      </div>

      {shown.length === 0 ? (
        <p className="text-muted-foreground">
          No entries match these filters. Try a wider date range.
        </p>
      ) : (
        <ol className="grid grid-cols-1 gap-3 sm:grid-cols-[repeat(auto-fill,minmax(270px,1fr))]">
          {shown.map((road, index) => (
            <li key={road.name} className="grid">
              <RoadTile
                rank={index + 1}
                road={road}
                weekMax={weekMax}
                range={range}
                since={activity.since}
                onShow={onShow}
              />
            </li>
          ))}
        </ol>
      )}
      <p className="mt-3.5 text-sm text-muted-foreground">
        A crossing counts toward both of its roads, so roads don&apos;t add up to the town total.
        Each card uses the same scale, so you can compare them. Striped weeks are missing some logs.
      </p>
    </section>
  )
}

function Header({ rank, total }: { rank: number; total: number }) {
  return (
    <div className="flex items-baseline justify-between">
      <span className="font-mono text-xs text-muted-foreground">#{rank}</span>
      <b
        className="text-display-3 tabular-nums leading-none"
        style={{ fontFamily: 'var(--font-display)' }}
      >
        {total.toLocaleString('en-US')}
      </b>
    </div>
  )
}

function ShowOnMap({ id, onShow }: { id: string; onShow: (id: string) => void }) {
  return (
    <button
      type="button"
      onClick={() => onShow(id)}
      className="mt-2.5 self-start text-sm font-medium text-primary hover:underline"
    >
      Show on the map →
    </button>
  )
}

function RoadTile({
  rank,
  road,
  weekMax,
  range,
  since,
  onShow,
}: {
  rank: number
  road: Road
  weekMax: number
  range: WeekRange
  since: string
  onShow: (id: string) => void
}) {
  return (
    <article className="flex flex-col rounded-lg border border-border bg-card p-4">
      <Header rank={rank} total={road.total} />
      <h3 className="mt-2 font-semibold leading-tight">{road.name}</h3>
      <WeekBars
        weeks={road.weeks.slice(range.first)}
        first={range.first}
        max={weekMax}
        flags={range.flags}
        since={since}
        noun="entries"
      />
      <ShowOnMap id={road.showId} onShow={onShow} />
    </article>
  )
}
