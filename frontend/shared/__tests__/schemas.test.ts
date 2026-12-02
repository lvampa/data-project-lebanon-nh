import { describe, it, expect } from 'vitest'
import {
  addressesSchema,
  incidentsSchema,
  placeCardSchema,
  propertiesSchema,
  staffSchema,
  statsSchema,
} from '../lib/schemas'

function firstIssuePath(result: {
  success: boolean
  error?: { issues: { path: PropertyKey[] }[] }
}) {
  return result.error?.issues[0]?.path
}

const incident = {
  case_number: '26-00001',
  reported_at: '2026-01-01T00:00:00',
  call_source: null,
  incident_type: 'THEFT',
  disposition: null,
  location: '1 Main St',
  officer: null,
  reference_number: null,
  source_url: 'https://example.com/log.pdf',
}

const property = {
  parcel_id: '001-2-3',
  location: '1 Main St',
  owner: 'Owner LLC',
  owner_address: null,
  land_use: 'Single Family',
  lot_size_acres: 0.25,
  year_built: 1980,
  building_sqft: 1200,
  assessed_land: 50000,
  assessed_building: 150000,
  assessed_total: 200000,
  assessment_year: 2025,
  detail_url: null,
}

const address = {
  id: 'main-st-1',
  kind: 'place',
  raw_address: '1 MAIN ST',
  normalized_address: '1 Main St',
  count: 3,
  place_total: 2,
  traffic_count: 0,
  nearby_traffic: 1,
  lat: 43.64,
  lng: -72.25,
  precision: 'exact',
  street_id: null,
  hidden: false,
  roads: [],
}

const staffMember = {
  id: 1,
  name: 'A Person',
  title: null,
  department: 'Clerk',
  division: null,
  email: null,
  phone: null,
  source_url: 'https://example.com/staff',
}

const stats = {
  total: 10,
  generated_at: '2026-01-01T00:00:00',
  since: '2025-01-01',
  by_type: [{ incident_type: 'THEFT', count: 2 }],
  by_weekday: [{ day: 'Mon', count: 2 }],
  by_hour: [{ hour: 3, count: 1 }],
  mapped_total: 8,
}

const call = {
  reported_at: null,
  incident_type: 'THEFT',
  disposition: null,
  call_source: null,
  category: 'premises',
  source_url: 'https://example.com/log.pdf',
  case_number: '26-00001',
  dispatched_at: null,
  arrived_at: null,
  cleared_at: null,
  officer: null,
}

const placeCard = {
  name: '1 Main St',
  kind: 'place',
  lat: 43.64,
  lng: -72.25,
  count: 1,
  categories: { premises: 1, traffic: 0, alarms: 0, checks: 0, admin: 0 },
  types: [['THEFT', 1]],
  outcomes: [['Report taken', 1]],
  calls: [call],
}

describe('incidentsSchema', () => {
  it('accepts a row from the exporter', () => {
    expect(incidentsSchema.parse([incident])).toEqual([incident])
  })

  it('rejects a row without a source_url', () => {
    const result = incidentsSchema.safeParse([incident, { ...incident, source_url: null }])
    expect(firstIssuePath(result)).toEqual([1, 'source_url'])
  })

  it('rejects a file that is not a list', () => {
    expect(incidentsSchema.safeParse({ rows: [] }).success).toBe(false)
  })
})

describe('propertiesSchema', () => {
  it('accepts a row from the exporter, with nulls and a fractional lot size', () => {
    expect(propertiesSchema.parse([property, { ...property, lot_size_acres: null }])).toHaveLength(
      2,
    )
  })

  it('rejects a fractional year_built', () => {
    const result = propertiesSchema.safeParse([{ ...property, year_built: 1980.5 }])
    expect(firstIssuePath(result)).toEqual([0, 'year_built'])
  })
})

describe('addressesSchema', () => {
  it('accepts a row from the exporter', () => {
    expect(addressesSchema.parse([address])).toEqual([address])
  })

  it('rejects an unknown precision', () => {
    const result = addressesSchema.safeParse([{ ...address, precision: 'rough' }])
    expect(firstIssuePath(result)).toEqual([0, 'precision'])
  })

  it('rejects a row from an older export without a kind', () => {
    expect(addressesSchema.safeParse([{ ...address, kind: undefined }]).success).toBe(false)
  })
})

describe('staffSchema', () => {
  it('accepts a row from the exporter', () => {
    expect(staffSchema.parse([staffMember])).toEqual([staffMember])
  })

  it('rejects a row without a department', () => {
    const result = staffSchema.safeParse([{ ...staffMember, department: undefined }])
    expect(firstIssuePath(result)).toEqual([0, 'department'])
  })
})

describe('statsSchema', () => {
  it('accepts the exporter file', () => {
    expect(statsSchema.parse(stats)).toEqual(stats)
  })

  it('rejects a file without by_hour', () => {
    const result = statsSchema.safeParse({ ...stats, by_hour: undefined })
    expect(firstIssuePath(result)).toEqual(['by_hour'])
  })
})

describe('placeCardSchema', () => {
  it('accepts a card from the exporter', () => {
    expect(placeCardSchema.parse(placeCard)).toEqual(placeCard)
  })

  it('rejects a call without a case number', () => {
    const result = placeCardSchema.safeParse({
      ...placeCard,
      calls: [{ ...call, case_number: null }],
    })
    expect(firstIssuePath(result)).toEqual(['calls', 0, 'case_number'])
  })
})
