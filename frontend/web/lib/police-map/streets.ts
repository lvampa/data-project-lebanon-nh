import type { ExpressionSpecification } from 'maplibre-gl'
import { streetOf } from '@/lib/police-map/format'

// Road names in the map tiles are spelled out: "N Main St" here is "North Main Street" there.
export const SUFFIX: Record<string, string> = {
  Rd: 'Road',
  St: 'Street',
  Ave: 'Avenue',
  Dr: 'Drive',
  Ln: 'Lane',
  Ct: 'Court',
  Pl: 'Place',
  Blvd: 'Boulevard',
  Pkwy: 'Parkway',
  Hwy: 'Highway',
  Cir: 'Circle',
  Ter: 'Terrace',
  Ext: 'Extension',
}
export const DIRECTION: Record<string, string> = { N: 'North', S: 'South', E: 'East', W: 'West' }

// Where a street may light. The tiles name White River Junction's South Main Street like
// Lebanon's, so the west edge follows the city boundary down the Connecticut River, traced
// from OpenStreetMap. The other edges are a plain box, so a road is not cut off where it
// leaves town.
const CITY_AREA = {
  type: 'Polygon' as const,
  coordinates: [
    [
      [-72.33032, 43.56],
      [-72.33032, 43.60027],
      [-72.32805, 43.60217],
      [-72.32839, 43.60703],
      [-72.3335, 43.61085],
      [-72.33496, 43.61497],
      [-72.33486, 43.61875],
      [-72.33248, 43.62505],
      [-72.32823, 43.6291],
      [-72.32743, 43.6311],
      [-72.3297, 43.63323],
      [-72.32906, 43.63551],
      [-72.3228, 43.63872],
      [-72.31599, 43.6407],
      [-72.3144, 43.64219],
      [-72.31382, 43.64514],
      [-72.31507, 43.64999],
      [-72.31451, 43.65427],
      [-72.31253, 43.65856],
      [-72.30863, 43.66275],
      [-72.30554, 43.66716],
      [-72.30309, 43.66886],
      [-72.30242, 43.67443],
      [-72.30151, 43.67525],
      [-72.3028, 43.67969],
      [-72.30597, 43.68325],
      [-72.30549, 43.69],
      [-72.17, 43.69],
      [-72.17, 43.56],
      [-72.33032, 43.56],
    ],
  ],
}

// The street or streets of a pin, as the tiles spell them. A place has its street after the
// name, a road is its own street, and an intersection lights both of its streets.
export function osmStreetNames(name: string): string[] {
  const street = (streetOf(name) ?? name)
    .replace(/\s*\(.*?\)\s*/g, '')
    .replace(/^\d+[A-Z]?(-\d+)?\s+/, '')
    .trim()
  return street
    .split(' and ')
    .map((part) =>
      part
        .split(' ')
        .map((word, i) => (i === 0 && DIRECTION[word]) || SUFFIX[word] || word)
        .join(' '),
    )
    .filter((part) => part !== '')
}

export function streetFilter(names: string[]): ExpressionSpecification {
  return ['all', ['in', ['get', 'name'], ['literal', names]], ['within', CITY_AREA]]
}

// Only a road, or a place with traffic on its street, lights the street.
export function streetsToLight(address: {
  kind: 'place' | 'road'
  nearby_traffic: number
  normalized_address: string | null
  raw_address: string
}): string[] {
  if (address.kind !== 'road' && address.nearby_traffic === 0) return []
  return osmStreetNames(address.normalized_address ?? address.raw_address)
}
