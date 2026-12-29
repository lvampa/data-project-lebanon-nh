// Hand-written placeholders in the shape of the planned export files. Nothing here is a real
// parcel, owner or address.
import type {
  ParcelDetail,
  PropertiesSummary,
  PropertyIndexRow,
  ZonesFile,
} from '@/lib/properties/types'

export const INDEX: PropertyIndexRow[] = [
  { mblu: '00/00/000//', location: '12 Example St', land_use: 'ONE FAM', assessed: 469700 },
  { mblu: '00/01/000//', location: '14 Example St', land_use: 'ONE FAM', assessed: 350000 },
  { mblu: '00/02/000//', location: '3 Sample Ave', land_use: null, assessed: null },
]

export const SUMMARY: PropertiesSummary = {
  read_on: '2026-11-23',
  assessment_year: 2025,
  revaluation_year: 2025,
  median_home: { value: 469700, previous_value: 341800 },
  tax_rates: [
    {
      year: 2025,
      county: 1.13,
      city: 8.1,
      local_school: 11.16,
      state_school: 1.14,
      total: 21.53,
      ratio: 97.9,
    },
    {
      year: 2026,
      county: 1.18,
      city: 8.15,
      local_school: 11.67,
      state_school: 1.16,
      total: 22.16,
      ratio: null,
    },
  ],
  fairness: {
    median_ratio: 97,
    sales: 128,
    period: 'Oct 2024 to Sep 2025',
    bands: [
      { low: 80, high: 90, count: 10 },
      { low: 90, high: 100, count: 60 },
      { low: 100, high: 110, count: 58 },
    ],
  },
  sales: {
    single_family: [
      { year: 2024, median: 400000, count: 90 },
      { year: 2025, median: 455000, count: 110 },
    ],
    condo: [{ year: 2025, median: 300000, count: 20 }],
    all: [{ year: 2025, median: 420000, count: 130 }],
  },
  owners: {
    company_share: 0.12,
    multi_family_company_share: 0.4,
    owners_with_5_plus: 33,
    mailing: { in_town: 700, elsewhere: 300 },
    largest: [
      {
        name: 'Example Holdings LLC',
        parcels: 1,
        kind: 'company',
        total_assessed: 780000,
        average_assessed: 780000,
        parcel_list: [{ mblu: '00/04/000//', location: '20 Sample St', assessed: 780000 }],
      },
    ],
  },
  land_use: [
    { group: 'Single-family', parcels: 60, value: 50 },
    { group: 'Condo', parcels: 20, value: 20 },
    { group: 'Commercial', parcels: 10, value: 20 },
    { group: 'Other', parcels: 10, value: 10 },
  ],
}

export const PARCEL: ParcelDetail = {
  mblu: '00/00/000//',
  location: '12 Example St',
  land_use: 'ONE FAM',
  zone: 'R3',
  neighborhood: '40',
  assessed: { year: 2025, land: 150000, building: 319700, total: 469700 },
  value_history: [
    { year: 2023, total: 341800 },
    { year: 2024, total: 341800 },
    { year: 2025, total: 469700 },
  ],
  owner: 'Owner A',
  co_owner: null,
  mailing: { in_town: true, state: 'NH' },
  sales: [
    { date: '2021-06-14', price: 455000, deed: 'Book 0000, Page 000' },
    { date: '2015-02-01', price: 1, deed: 'Book 0000, Page 001' },
  ],
  year_built: 1974,
  acres: 0.42,
  building_sqft: 1850,
  bedrooms: 3,
  bathrooms: 2,
  features: ['Shed'],
  record_url: 'https://example.org/record/1',
  read_on: '2026-11-23',
}

export const ZONES: ZonesFile = {
  stub: true,
  zones: [
    {
      code: 'R3',
      name: 'Residential 3',
      summary: 'Placeholder: homes on small lots.',
      ordinance_url: 'https://example.org/zoning#r3',
    },
  ],
}
