// SAMPLE DATA. Every number below is made up to show the layout of "What's being built". Replace
// this file with the permit export. The page labels the section "Sample data" until then.
import type { Permit, PermitsByYear } from './types'

export const SAMPLE_PERMITS_BY_YEAR: PermitsByYear = {
  stub: true,
  years: [
    {
      year: 2022,
      by_type: { residential: 310, commercial: 85, demolition: 12, solar: 40, other: 150 },
      total_value: 91000000,
    },
    {
      year: 2023,
      by_type: { residential: 295, commercial: 90, demolition: 9, solar: 55, other: 160 },
      total_value: 78000000,
    },
  ],
}

export const SAMPLE_HOUSING_BY_SIZE = [
  { size: '1 unit', units: 120 },
  { size: '2 to 4 units', units: 45 },
  { size: '5 or more units', units: 210 },
]

export const SAMPLE_RECENT_PERMITS: Permit[] = [
  {
    permit_number: '2023-0000',
    mblu: '00/00/000//',
    location: '12 Example St',
    type: 'Residential building permit',
    description: 'Deck',
    applied: '2023-04-18',
    issued: '2023-05-02',
    value: 12000,
  },
  {
    permit_number: '2023-0001',
    mblu: '00/01/000//',
    location: '14 Example St',
    type: 'Solar array permit',
    description: 'Roof solar',
    applied: '2023-06-01',
    issued: '2023-06-20',
    value: 28000,
  },
]
