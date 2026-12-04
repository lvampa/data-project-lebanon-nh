import type { ElectionsFile } from '@/lib/elections/types'

export type Population = ElectionsFile['population']

export const popFor = (population: Population, name: string): number[] =>
  population.places.find((place) => place.name === name)?.values ?? []

// Percent change from the value at `index`, for each year from there on.
export function growthSince(values: number[], index: number): number[] {
  return values.slice(index).map((v) => (v / values[index] - 1) * 100)
}

// A tick spacing that gives about six or fewer lines.
export const niceStep = (span: number): number =>
  [0.5, 1, 2, 2.5, 5, 10].find((s) => span / s <= 6) ?? 10

export const signed = (value: number, digits = 1): string =>
  (value >= 0 ? '+' : '−') + Math.abs(value).toFixed(digits)
