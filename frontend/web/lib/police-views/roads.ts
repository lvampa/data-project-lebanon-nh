import { hiddenCallsByStreet } from '@/lib/police-map/approximate'
import { pinTotal } from '@/lib/police-map/map-style'
import type { Address } from '@/lib/types'
import type { RoadInfo } from './activity'

export interface Road {
  name: string
  // The entries on the road, the places listed on it and every crossing and point on it. A
  // crossing counts toward both of its roads.
  total: number
  // The same things, by week.
  weeks: number[]
  // The pin "Show on the map" opens: the road's own, or its busiest pin when it has none kept.
  showId: string
}

interface Acc {
  info: RoadInfo
  total: number
  weeks: number[]
  ownKept: boolean
  busiest: { id: string; n: number } | null
}

function addWeeks(into: number[], weeks: number[]): number[] {
  const sum = [...into, ...new Array(Math.max(0, weeks.length - into.length)).fill(0)]
  weeks.forEach((value, week) => (sum[week] += value))
  return sum
}

// The roads come busiest first. Each pin adds its count to every road the export lists on it,
// so a crossing counts toward both of its roads. `addresses` carry the counts the filters
// keep, as the map's do, and `weeks` has each pin's entries by week, keyed by index into
// `addresses`. A road with nothing kept is left out, as on the map.
export function buildRoads(
  addresses: Address[],
  weeks: Map<number, number[]>,
  roads: RoadInfo[],
): Road[] {
  const listedOn = hiddenCallsByStreet(addresses)
  const byId = new Map<string, Acc>(
    roads.map((info) => [info.id, { info, total: 0, weeks: [], ownKept: false, busiest: null }]),
  )

  addresses.forEach((address, index) => {
    if (address.kind !== 'road' || address.hidden) return
    const n = pinTotal(address, listedOn)
    if (n === 0) return
    for (const id of address.roads) {
      const road = byId.get(id)
      if (!road) continue
      road.total += n
      road.weeks = addWeeks(road.weeks, weeks.get(index) ?? [])
      if (address.id === road.info.pin) road.ownKept = true
      if (!road.busiest || n > road.busiest.n) road.busiest = { id: address.id, n }
    }
  })

  return [...byId.values()]
    .filter((road) => road.total > 0)
    .map((road) => ({
      name: road.info.name,
      total: road.total,
      weeks: road.weeks,
      showId: road.ownKept ? road.info.pin! : road.busiest!.id,
    }))
    .sort((a, b) => b.total - a.total || a.name.localeCompare(b.name))
}
