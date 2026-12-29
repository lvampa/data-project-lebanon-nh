import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import type * as z from 'zod/mini'
import {
  addressesSchema,
  budgetsFileSchema,
  electionsFileSchema,
  meetingsFileSchema,
  ownersFileSchema,
  parcelDetailSchema,
  placeCardSchema,
  propertiesSummarySchema,
  propertyIndexSchema,
  staffSchema,
  statsSchema,
  zonesFileSchema,
} from '@project/ui/lib/schemas'
import { DATA_FILES, placeFile } from '@/lib/data'
import { decodeActivity, type ActivityFile } from '@/lib/police-views/activity'
import { parcelFile } from '@/lib/properties/format'
import { respond } from '../scripts/sample/respond'

const WEB_DIR = path.resolve(__dirname, '..')

// Reads a file the way the sample server answers for it, so a built file like meetings.json counts.
function sample(filename: string): unknown {
  const { status, body } = respond(filename, undefined, new Date())
  expect(status, `${filename} is missing from sample-data`).toBe(200)
  return JSON.parse(body ?? 'null')
}

describe('sample data', () => {
  it('has every file the site reads, in the shape its schema expects', () => {
    const schemas: Record<string, z.ZodMiniType | undefined> = {
      [DATA_FILES.addresses]: addressesSchema,
      [DATA_FILES.budgets]: budgetsFileSchema,
      [DATA_FILES.elections]: electionsFileSchema,
      [DATA_FILES.meetings]: meetingsFileSchema,
      [DATA_FILES.propertiesIndex]: propertyIndexSchema,
      [DATA_FILES.propertiesSummary]: propertiesSummarySchema,
      [DATA_FILES.propertiesOwners]: ownersFileSchema,
      [DATA_FILES.propertiesZones]: zonesFileSchema,
      [DATA_FILES.staff]: staffSchema,
      [DATA_FILES.stats]: statsSchema,
    }
    for (const filename of Object.values(DATA_FILES)) {
      const body = sample(filename)
      const schema = schemas[filename]
      if (schema) schema.parse(body)
    }
  })

  it('has a place card for every address', () => {
    const addresses = addressesSchema.parse(sample(DATA_FILES.addresses))
    expect(addresses.length).toBeGreaterThan(0)
    for (const address of addresses) placeCardSchema.parse(sample(placeFile(address.id)))
  })

  it('has a parcel file for every row of the property index', () => {
    const rows = propertyIndexSchema.parse(sample(DATA_FILES.propertiesIndex))
    expect(rows.length).toBeGreaterThan(0)
    for (const row of rows) parcelDetailSchema.parse(sample(parcelFile(row.mblu)))
  })

  it('has an activity file that keeps every entry', () => {
    const addresses = addressesSchema.parse(sample(DATA_FILES.addresses))
    const file = sample(DATA_FILES.activity) as ActivityFile
    expect(decodeActivity(file, addresses).size).toBe(file.columns.pin.length)
  })

  it('stays out of the built site', () => {
    expect(existsSync(path.join(WEB_DIR, 'public', 'sample-data'))).toBe(false)
    expect(readFileSync(path.join(WEB_DIR, 'next.config.ts'), 'utf8')).not.toContain('sample-data')
    const deploy = readFileSync(path.join(WEB_DIR, '../../scripts/deploy.sh'), 'utf8')
    expect(deploy).not.toContain('sample-data')
  })
})
