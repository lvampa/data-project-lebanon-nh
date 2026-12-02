// The shape of each exported JSON file. The TypeScript types are inferred from these, so a
// field is described once. zod/mini keeps the client bundle small; the classic API pulls in
// every locale.
import * as z from 'zod/mini'

const nullableString = z.nullable(z.string())
const nullableInt = z.nullable(z.int())

export const incidentSchema = z.object({
  case_number: nullableString,
  reported_at: nullableString,
  call_source: nullableString,
  incident_type: nullableString,
  disposition: nullableString,
  location: nullableString,
  officer: nullableString,
  reference_number: nullableString,
  source_url: z.string(),
})

export const propertySchema = z.object({
  parcel_id: z.string(),
  location: nullableString,
  owner: nullableString,
  owner_address: nullableString,
  land_use: nullableString,
  lot_size_acres: z.nullable(z.number()),
  year_built: nullableInt,
  building_sqft: nullableInt,
  assessed_land: nullableInt,
  assessed_building: nullableInt,
  assessed_total: nullableInt,
  assessment_year: nullableInt,
  detail_url: nullableString,
})

const placeKind = z.enum(['place', 'road'])

export const addressSchema = z.object({
  // A slug of the normalized address. It names the place's card, data/places/<id>.json.
  id: z.string(),
  // A road is a bare street, an intersection or a highway.
  kind: placeKind,
  raw_address: z.string(),
  normalized_address: nullableString,
  count: z.int(),
  // The incidents at a place from any caller plus every alarm, which its card and the Places tab
  // lead with. Null for a road and for the police station, which have no such total.
  place_total: nullableInt,
  // The traffic counted nowhere. For a place, the part with no street pin to fold onto,
  // usually none. For a road, all its traffic, which is inside `count`.
  traffic_count: z.int(),
  // The traffic at a place, folded onto its street or not, for its "stops nearby" line.
  // Never add it to a count or a total.
  nearby_traffic: z.int(),
  lat: z.number(),
  lng: z.number(),
  // 'approximate' when the point is only somewhere on the place's street.
  precision: z.enum(['exact', 'approximate']),
  // The street pin an approximate place is listed on, when it has one.
  street_id: nullableString,
  // True when the place has no pin of its own. It stays in the list so counts and ranks
  // are unchanged, and the map leaves it out.
  hidden: z.boolean(),
  // The roads a street pin counts toward, as ids in activity.json's `roads`: one for a road,
  // two for a crossing. Empty for a place, which counts through its street's pin.
  roads: z.array(z.string()),
})

export const staffMemberSchema = z.object({
  id: z.int(),
  name: z.string(),
  title: nullableString,
  department: z.string(),
  division: nullableString,
  email: nullableString,
  phone: nullableString,
  source_url: z.string(),
})

export const typeStatSchema = z.object({
  incident_type: z.string(),
  count: z.int(),
})

export const weekdayStatSchema = z.object({
  day: z.string(),
  count: z.int(),
})

export const hourStatSchema = z.object({
  hour: z.int(),
  count: z.int(),
})

export const statsSchema = z.object({
  total: z.int(),
  generated_at: z.string(),
  since: z.string(),
  by_type: z.array(typeStatSchema),
  by_weekday: z.array(weekdayStatSchema),
  by_hour: z.array(hourStatSchema),
  // The entries in range that are on a pin, which `by_type`, `by_weekday` and `by_hour` count.
  // `total` is every entry in range.
  mapped_total: z.int(),
})

// One call on a place's card.
export const placeCallSchema = z.object({
  reported_at: nullableString,
  incident_type: nullableString,
  disposition: nullableString,
  call_source: nullableString,
  category: z.string(),
  source_url: z.string(),
  case_number: z.string(),
  dispatched_at: nullableString,
  arrived_at: nullableString,
  cleared_at: nullableString,
  officer: nullableString,
})

const countPair = z.tuple([z.string(), z.int()])

// data/places/<id>.json: the report card for one pin.
export const placeCardSchema = z.object({
  name: z.string(),
  kind: placeKind,
  lat: z.number(),
  lng: z.number(),
  count: z.int(),
  categories: z.object({
    premises: z.int(),
    traffic: z.int(),
    alarms: z.int(),
    checks: z.int(),
    admin: z.int(),
  }),
  // [incident type, calls]. A road lists every type, and a place only what happened there.
  types: z.array(countPair),
  // [disposition, calls], for the calls at the place itself.
  outcomes: z.array(countPair),
  calls: z.array(placeCallSchema),
})

export const incidentsSchema = z.array(incidentSchema)
export const propertiesSchema = z.array(propertySchema)
export const addressesSchema = z.array(addressSchema)
export const staffSchema = z.array(staffMemberSchema)
