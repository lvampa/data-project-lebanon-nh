import { readdirSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  ownersFileSchema,
  parcelDetailSchema,
  propertiesSummarySchema,
  propertyIndexSchema,
  zonesFileSchema,
} from '@project/ui/lib/schemas'
import { parcelFile } from '@/lib/properties/format'

// The files report-gen's own test writes for a made-up town. That test compares its output with
// them, so a change to the export that these schemas reject fails here.
const FIXTURE = path.resolve(__dirname, '../../../tools/report-gen/tests/export-fixture/properties')

const read = (name: string): unknown => JSON.parse(readFileSync(path.join(FIXTURE, name), 'utf8'))

// A zod object drops a key it does not name, so a file is accepted only when parsing it gives
// back the same data. A key the export writes and the schema lacks fails here.
function expectAccepted(schema: { parse: (value: unknown) => unknown }, name: string): void {
  const raw = read(name)
  expect(schema.parse(raw), `${name} has a key the schema does not name`).toEqual(raw)
}

describe('report-gen properties export', () => {
  it('writes an index, a summary, owners and zones the schemas accept, with no extra keys', () => {
    expectAccepted(propertyIndexSchema, 'index.json')
    expectAccepted(propertiesSummarySchema, 'summary.json')
    expectAccepted(ownersFileSchema, 'owners.json')
    expectAccepted(zonesFileSchema, 'zones.json')
  })

  it('writes one file per indexed parcel, named the way the page asks for it', () => {
    const index = propertyIndexSchema.parse(read('index.json'))
    const files = new Set(readdirSync(FIXTURE))
    expect(index.length).toBeGreaterThan(0)
    for (const row of index) {
      const name = decodeURIComponent(parcelFile(row.mblu).replace('properties/', ''))
      expect(files.has(name), `${row.mblu} has no file`).toBe(true)
      expectAccepted(parcelDetailSchema, name)
    }
  })

  it('keeps a parcel the assessor says little about, with nulls where it has no value', () => {
    const bare = parcelDetailSchema.parse(read('00-04-000--.json'))
    expect(bare.mailing).toBeNull()
    expect(bare.bedrooms).toBeNull()
    expect(bare.bathrooms).toBeNull()
  })
})
