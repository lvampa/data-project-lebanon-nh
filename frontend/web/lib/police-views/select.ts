import type { Address } from '@/lib/types'
import { CATEGORY_KEYS, type Activity } from './activity'
import { KINDS, inTimeOfDay, rangeDays, type Filters } from './filters'

// What a view counts. `all` is every entry, for the map, busy times and officers.
// `place` is a place's total, for Places and the place's card, which the export marks on each
// entry.
export type Lens = 'all' | 'place'

// The last day the log covers, which the date ranges count back from.
export function lastDayOf(activity: Activity): number {
  let last = 0
  for (let i = 0; i < activity.size; i++) if (activity.day[i] > last) last = activity.day[i]
  return last
}

// 1 for each entry the filters keep, in entry order.
export function selectEntries(activity: Activity, filters: Filters, lens: Lens): Uint8Array {
  const kept = new Uint8Array(activity.size)
  const firstDay = lastDayOf(activity) - rangeDays(filters.range) + 1
  const kindCategory = KINDS.find((kind) => kind.id === filters.kind)!.category
  const onlyCategory = kindCategory === null ? -1 : CATEGORY_KEYS.indexOf(kindCategory)
  // An officer no entry names keeps nothing, rather than everything.
  const officer = filters.officer === null ? -1 : activity.officers.indexOf(filters.officer)

  for (let i = 0; i < activity.size; i++) {
    if (activity.day[i] < firstDay) continue
    if (!inTimeOfDay(activity.hour[i], filters.time)) continue
    if (filters.officer !== null && activity.officer[i] !== officer) continue
    if (lens === 'place') {
      if (!activity.place[i]) continue
    } else if (filters.kind === 'traffic') {
      // A crash or parking problem in a lot is traffic too, though it counts at the place.
      if (!activity.traffic[i]) continue
    } else if (onlyCategory >= 0 && activity.category[i] !== onlyCategory) {
      continue
    }
    kept[i] = 1
  }
  return kept
}

// What the Roads tab counts from the entries the filters keep. Under Traffic, a crash or a
// parking problem in a lot counts at its place and not on a road, so only the entries on a
// road pin stay. Otherwise a place listed on its street would add its lot entries to the
// street, and a place with a pin of its own would add them to nothing.
export function roadEntries(
  activity: Activity,
  addresses: Address[],
  kept: Uint8Array,
  filters: Filters,
): Uint8Array {
  if (filters.kind !== 'traffic') return kept
  return kept.map((value, i) => (value && addresses[activity.pin[i]].kind === 'road' ? 1 : 0))
}
