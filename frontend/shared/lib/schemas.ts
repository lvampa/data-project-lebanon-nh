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
  total_assessed: z.number(),
  average_assessed: z.number(),
})

// Every owner with a kind, the most parcels first.
export const ownersFileSchema = z.array(
  z.extend(ownerRowSchema, {
    // Largest assessed first.
    parcel_list: z.array(
      z.object({ mblu: z.string(), location: z.string(), assessed: z.number() }),
    ),
  }),
)

// FHFA's annual house price index. Only the ratio of two years means anything.
export const priceSeriesSchema = z.object({
  id: z.enum(['lebanon_area', 'nh', 'vt', 'me', 'us']),
  name: z.string(),
  // Oldest first, whole years only.
  years: z.array(z.object({ year: z.number(), index: z.number() })),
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
  // Both optional because the site deploys before the data is published again.
  // Make them required once it has been.
  price_index: z.optional(z.array(priceSeriesSchema)),
  // The day of the latest recorded sale, YYYY-MM-DD.
  sales_through: z.optional(z.string()),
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
  // Whether the mail goes to Lebanon or West Lebanon, by ZIP, and the state. No street or town.
  mailing: z.nullable(z.object({ in_town: z.boolean(), state: nullableString })),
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

// Elections: elections.json. The export writes turnout, races and questions today. The fields
// from the sample ballots and the `officials` block are what it will add. A field the export has
// nothing for may be left out or null.

// Votes in Ward 1, 2 and 3. A ward the race was not on is null, not 0 votes.
export const wardVotesSchema = z.tuple([nullableNumber, nullableNumber, nullableNumber])

export const raceSchema = z.object({
  office: z.string(),
  seats: z.number(),
  term: z.string(),
  // The party ballot of a primary race, such as "Democratic". Other races leave it out.
  ballot: z.optional(z.string()),
  // Candidate name and votes. The sheets' unnamed write-in row is spelled "Write-in".
  candidates: z.array(z.tuple([z.string(), wardVotesSchema])),
})

const maybe = <T extends z.ZodMiniType>(shape: T) => z.optional(z.nullable(shape))

export const questionSchema = z.object({
  // The heading in the clerk's sheet, such as "ARTICLE 2".
  name: z.string(),
  // The ballot's own wording, word for word.
  text: nullableString,
  // The share of yes votes needed, when a source says. For a state question it is not used.
  threshold: nullableNumber,
  threshold_source: maybe(z.enum(['ballot', 'sheet'])),
  // Lebanon's votes. For a state question this is only how Lebanon voted.
  yes: wardVotesSchema,
  no: wardVotesSchema,
  // Names the question's page. Without one the page builds it from the date, body and name.
  id: maybe(z.string()),
  body: maybe(z.enum(['city', 'school', 'state'])),
  // Written by AI and not verified. The page labels it and shows it after `text`.
  ai_summary: maybe(z.string()),
  effective: maybe(z.string()),
  // Only figures printed on the ballot.
  cost: maybe(z.object({ amount: z.number(), funding: z.string(), from_taxes: z.boolean() })),
  recommendations: maybe(z.array(z.object({ by: z.string(), yes: z.number(), no: z.number() }))),
  // The sample ballot. The page links `url`, so check_export's LINK_FIELDS needs it.
  source: maybe(z.object({ url: z.string(), page: nullableNumber })),
  // Placeholder data, which the page labels. The export never writes it.
  stub: z.optional(z.boolean()),
})

export const officialSchema = z.object({
  body: z.enum(['City Council', 'School Board', 'Library Board of Trustees', 'Ward officers']),
  // "Ward 2" or "At-large" for council seats. A ward officer's seat starts with "Ward N".
  seat: z.string(),
  // Null when a write-in won and the clerk did not publish the name.
  holder: nullableString,
  // `role` and `since` wait for the city council data, which is separate from elections.
  role: maybe(z.string()),
  // YYYY-MM.
  term_ends: nullableString,
  // The officials come from election winners only. Appointments and vacancies are council data.
  how: z.enum(['elected', 'write-in']),
  // YYYY-MM.
  since: maybe(z.string()),
  race: z.nullable(
    z.object({
      // The election's date and the race's office, as in `elections`.
      date: z.string(),
      office: z.string(),
      margin: nullableNumber,
      uncontested: z.boolean(),
      // Which race it is when the election has several with the same office name, counting
      // from 1. Left out for the first.
      position: z.optional(z.number()),
    }),
  ),
  note: maybe(z.string()),
})

export const officialsBlockSchema = z.object({
  // Placeholder data, which the page labels. The export never writes it.
  stub: z.optional(z.boolean()),
  // YYYY-MM-DD.
  as_of: z.string(),
  officials: z.array(officialSchema),
})

// `checklist` is the names on the ward's checklist. March sheets call it "registered voters",
// state sheets "names on checklist", and they are not quite the same count.
const wardCountSchema = z.object({ checklist: z.number(), ballots: z.number() })

const electionFields = {
  date: z.string(),
  kind: z.enum(['city', 'primary', 'general', 'presidential']),
  preliminary: z.optional(z.boolean()),
  note: z.optional(z.string()),
  races: z.optional(z.array(raceSchema)),
  questions: z.optional(z.array(questionSchema)),
  sources: z.optional(
    z.array(z.object({ label: z.string(), source_url: z.string(), fetched_at: z.string() })),
  ),
}

// An election has ward counts or the reason it has none, never both.
export const electionSchema = z.union([
  z.object({
    ...electionFields,
    // Ward 1, 2 and 3, in that order.
    wards: z.tuple([wardCountSchema, wardCountSchema, wardCountSchema]),
    missing: z.optional(z.undefined()),
  }),
  z.object({
    ...electionFields,
    missing: z.string(),
    wards: z.optional(z.undefined()),
  }),
])

const ringSchema = z.array(z.tuple([z.number(), z.number()]))

export const electionsFileSchema = z.object({
  elections: z.array(electionSchema),
  wards: z.object({ '1': ringSchema, '2': ringSchema, '3': ringSchema }),
  population: z.object({
    years: z.array(z.number()),
    places: z.array(z.object({ name: z.string(), values: z.array(z.number()) })),
  }),
  officials: z.optional(officialsBlockSchema),
})

// Government: meetings.json, as tools/report-gen/src/meetings.rs writes it.
// `starts_at` has no offset: it is Lebanon local time (America/New_York), so a page reads it
// as Eastern, never as the browser's zone. `title` and `location` stay null until the person
// check clears them. `status` is Govinity's own free text.
export const meetingSchema = z.object({
  id: z.int(),
  title: nullableString,
  starts_at: nullableString,
  // Slugs that join to `boards[].slug`.
  boards: z.array(z.string()),
  location: nullableString,
  status: nullableString,
  url: z.string(),
  // In this order: agenda, minutes, recording, transcript.
  has: z.array(z.enum(['agenda', 'minutes', 'recording', 'transcript'])),
})

export const boardSummarySchema = z.object({
  name: z.string(),
  slug: z.string(),
  // Meetings held, by year, cancelled ones left out. The current year is partial.
  held_by_year: z.record(z.string(), z.int()),
  // YYYY-MM-DD.
  last_held: nullableString,
})

export const meetingsFileSchema = z.object({
  // RFC 3339, UTC.
  generated_at: z.string(),
  boards: z.array(boardSummarySchema),
  meetings: z.array(meetingSchema),
})

// Government: budgets.json. The export does not write it yet, so this is the proposed shape.
// `kind` keeps revenue and spending apart, and a total never adds the two. An `amounts` year
// is null when that year's book is not parsed yet, which is not the same as zero.
export const budgetFigureSchema = z.object({
  // Dollars, with cents.
  amount: z.number(),
  // 'approved' is the year's own adopted figure. 'amended' is the prior-year column of the
  // next year's book.
  basis: z.enum(['approved', 'amended']),
  // The fiscal year of the book the figure came from. It joins to `sources[].fiscal_year`.
  source: z.int(),
})

export const budgetDepartmentSchema = z.object({
  fund_code: z.string(),
  kind: z.enum(['spending', 'revenue']),
  // Title case.
  name: z.string(),
  // The heading as the PDF prints it.
  printed_name: z.string(),
  // Keyed by year, as a string.
  amounts: z.record(z.string(), z.nullable(budgetFigureSchema)),
  line_items: z.int(),
})

export const budgetsFileSchema = z.object({
  generated_at: z.string(),
  years: z.array(z.int()),
  funds: z.array(z.object({ code: z.string(), name: z.string() })),
  sources: z.array(
    z.object({
      fiscal_year: z.int(),
      document: z.string(),
      label: z.string(),
      url: z.string(),
    }),
  ),
  departments: z.array(budgetDepartmentSchema),
})
