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
export const addressesSchema = z.array(addressSchema)
export const staffSchema = z.array(staffMemberSchema)

// Properties: the files the export will write under properties/.
//
// For the export: a parcel's file is named by its MBLU with each "/" turned into "-", so
// "00/00/000//" is properties/00-00-000--.json. Every URL field is a link the page shows, so
// check_export's LINK_FIELDS needs them: record_url, ordinance_url, state_record_url and the
// url of a board mention.
const nullableNumber = z.nullable(z.number())

export const propertyIndexRowSchema = z.object({
  mblu: z.string(),
  location: z.string(),
  // The assessor's land-use code, such as "ONE FAM". `typeLabel` makes it readable.
  land_use: nullableString,
  assessed: nullableNumber,
})

export const propertyIndexSchema = z.array(propertyIndexRowSchema)

export const taxRateSchema = z.object({
  year: z.number(),
  // Dollars per $1,000 of assessed value.
  county: z.number(),
  city: z.number(),
  local_school: z.number(),
  state_school: z.number(),
  total: z.number(),
  // The city's assessment ratio, in percent, when the table gives one.
  ratio: nullableNumber,
})

const yearlySalesSchema = z.object({ year: z.number(), median: z.number(), count: z.number() })

export const ownerRowSchema = z.object({
  name: z.string(),
  parcels: z.number(),
  kind: z.enum(['company', 'institution', 'government']),
})

export const propertiesSummarySchema = z.object({
  // The day the assessor's database was read, YYYY-MM-DD.
  read_on: z.string(),
  assessment_year: z.number(),
  revaluation_year: z.number(),
  median_home: z.object({ value: z.number(), previous_value: nullableNumber }),
  // Oldest first.
  tax_rates: z.array(taxRateSchema),
  fairness: z.object({
    median_ratio: z.number(),
    sales: z.number(),
    // For example "Oct 2024 to Sep 2025".
    period: z.string(),
    // Assessed value over sale price, in percent, in equal-width bands.
    bands: z.array(z.object({ low: z.number(), high: z.number(), count: z.number() })),
  }),
  sales: z.object({
    single_family: z.array(yearlySalesSchema),
    condo: z.array(yearlySalesSchema),
    all: z.array(yearlySalesSchema),
  }),
  owners: z.object({
    company_share: z.number(),
    multi_family_company_share: nullableNumber,
    owners_with_5_plus: z.number(),
    mailing: z.object({ in_town: z.number(), elsewhere: z.number() }),
    largest: z.array(ownerRowSchema),
  }),
  // Five groups plus "Other".
  land_use: z.array(z.object({ group: z.string(), parcels: z.number(), value: z.number() })),
})

export const permitSchema = z.object({
  permit_number: z.string(),
  mblu: z.string(),
  location: z.string(),
  type: z.string(),
  description: z.string(),
  applied: z.string(),
  issued: nullableString,
  value: nullableNumber,
})

// A block the export has not built yet is marked `stub: true`, and the page labels it.
const stubbed = <T extends z.ZodMiniType>(shape: T) =>
  z.intersection(z.object({ stub: z.boolean() }), shape)

const floodSchema = z.object({
  in_sfha: z.boolean(),
  zones: z.array(z.string()),
  share_of_lot: nullableNumber,
  source_date: z.string(),
})

const boardMentionSchema = z.object({
  date: z.string(),
  board: z.string(),
  kind: z.string(),
  title: z.string(),
  url: z.string(),
})

const ownerCompanySchema = z.object({
  name: z.string(),
  status: z.string(),
  formed: nullableString,
  state_record_url: z.string(),
  other_parcels: nullableNumber,
})

export const saleSchema = z.object({
  date: z.string(),
  // Under $100 is a transfer with no sale price.
  price: nullableNumber,
  deed: nullableString,
})

export const parcelDetailSchema = z.object({
  mblu: z.string(),
  location: z.string(),
  land_use: nullableString,
  zone: nullableString,
  neighborhood: nullableString,
  assessed: z.object({
    year: z.number(),
    land: nullableNumber,
    building: nullableNumber,
    total: z.number(),
  }),
  value_history: z.array(z.object({ year: z.number(), total: z.number() })),
  owner: nullableString,
  co_owner: nullableString,
  // Town and state only, never a street address.
  mailing: z.nullable(z.object({ town: z.string(), state: z.string() })),
  sales: z.array(saleSchema),
  year_built: nullableNumber,
  acres: nullableNumber,
  building_sqft: nullableNumber,
  bedrooms: nullableNumber,
  bathrooms: nullableNumber,
  features: z.array(z.string()),
  // The city assessor's page for this parcel.
  record_url: nullableString,
  read_on: z.string(),
  permits: z.optional(stubbed(z.object({ rows: z.array(permitSchema) }))),
  flood: z.optional(stubbed(floodSchema)),
  board_mentions: z.optional(stubbed(z.object({ rows: z.array(boardMentionSchema) }))),
  owner_company: z.optional(stubbed(ownerCompanySchema)),
})

export const zonesFileSchema = z.object({
  stub: z.boolean(),
  zones: z.array(
    z.object({
      code: z.string(),
      name: z.string(),
      summary: z.string(),
      ordinance_url: z.string(),
    }),
  ),
})

// Section 8, "What's being built", until the permit data is exported.
export const permitsByYearSchema = z.object({
  stub: z.boolean(),
  years: z.array(
    z.object({
      year: z.number(),
      by_type: z.object({
        residential: z.number(),
        commercial: z.number(),
        demolition: z.number(),
        solar: z.number(),
        other: z.number(),
      }),
      total_value: z.number(),
    }),
  ),
})
