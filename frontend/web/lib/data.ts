import type * as z from 'zod/mini'

// Where the exported JSON lives. A build points NEXT_PUBLIC_DATA_URL at the data host. Without
// it the pages ask /data, which nothing serves, so they show the error state. An empty value,
// as an unset CI variable gives, counts as unset.
const DATA_URL = (process.env.NEXT_PUBLIC_DATA_URL || '/data').replace(/\/+$/, '')

// Every file the site fetches, so a name is spelled once.
export const DATA_FILES = {
  activity: 'activity.json',
  addresses: 'addresses.json',
  budgets: 'budgets.json',
  elections: 'elections.json',
  meetings: 'meetings.json',
  propertiesIndex: 'properties/index.json',
  propertiesSummary: 'properties/summary.json',
  propertiesOwners: 'properties/owners.json',
  propertiesZones: 'properties/zones.json',
  staff: 'staff.json',
  stats: 'stats.json',
} as const

export function placeFile(id: string): string {
  return `places/${encodeURIComponent(id)}.json`
}

function dataUrl(filename: string): string {
  return `${DATA_URL}/${filename}`
}

// A file that does not match its schema throws like a failed fetch, so the page shows the
// error state instead of crashing on a missing field. Without a schema the JSON is trusted.
export async function fetchDataFile<T>(
  filename: string,
  { signal, schema }: { signal?: AbortSignal; schema?: z.ZodMiniType<T> } = {},
): Promise<T> {
  const response = await fetch(dataUrl(filename), { signal })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  const body: unknown = await response.json()
  return schema ? schema.parse(body) : (body as T)
}
