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
