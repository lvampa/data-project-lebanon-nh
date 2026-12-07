import type { PropertyIndexRow, TaxRate } from './types'

export const money = (value: number): string => '$' + Math.round(value).toLocaleString('en-US')

// The estimate is the value over $1,000 times the rate, to the dollar.
export const taxEstimate = (assessed: number, ratePer1000: number): number =>
  Math.round((assessed / 1000) * ratePer1000)

export const latestRate = (rates: TaxRate[]): TaxRate | undefined => rates.at(-1)

// The assessor's codes are abbreviations in capitals. Known ones get a plain name, and any other
// is spelled out as far as its abbreviations are known.
const TYPE_LABELS: Record<string, string> = { 'ONE FAM': 'Single-family home' }
const WORDS: Record<string, string> = {
  fam: 'family',
  res: 'residential',
  comm: 'commercial',
  ind: 'industrial',
}

export function typeLabel(code: string | null): string | null {
  if (!code) return null
  const known = TYPE_LABELS[code.trim().toUpperCase()]
  if (known) return known
  const words = code
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .map((word) => WORDS[word] ?? word)
  const text = words.join(' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

// The parcel's file name, for example "00/00/000//" is properties/00-00-000--.json.
export const parcelFile = (mblu: string): string =>
  `properties/${encodeURIComponent(mblu.replaceAll('/', '-'))}.json`

export const parcelHref = (mblu: string): string =>
  `/properties/parcel?id=${encodeURIComponent(mblu)}`

const normalize = (text: string): string => text.toLowerCase().replace(/\s+/g, ' ').trim()

// Parcels whose address contains every word typed, in any order. Owners are not searched.
export function searchByAddress(rows: PropertyIndexRow[], query: string): PropertyIndexRow[] {
  const words = normalize(query).split(' ').filter(Boolean)
  if (words.length === 0) return []
  return rows.filter((row) => {
    const address = normalize(row.location)
    return words.every((word) => address.includes(word))
  })
}
