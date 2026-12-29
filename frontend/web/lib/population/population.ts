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

// Which years to label on an x axis, so the labels never crowd. The last year is always one.
export function yearTicks(years: number[]): number[] {
  const every = years.length > 10 ? 3 : years.length > 6 ? 2 : 1
  return years.filter((_, k) => k % every === 0 || k === years.length - 1)
}

// A year's change this large is worth telling a reader about.
const JUMP_PERCENT = 10

export interface Jump {
  place: string
  year: number
  percent: number
}

export function sharpChanges({ years, places }: Population): Jump[] {
  return places.flatMap(({ name, values }) =>
    values.slice(1).flatMap((value, i) => {
      const percent = (value / values[i] - 1) * 100
      return Math.abs(percent) > JUMP_PERCENT ? [{ place: name, year: years[i + 1], percent }] : []
    }),
  )
}

// The year the growth tile starts at. The Census series changes between 2019 and 2020, so this
// is the earliest start that stays inside one series.
export const GROWTH_FROM = 2020

export interface Change {
  count: number
  percent: number
}

// One place's change from one year to a later one, or null when either estimate is not there.
export function changeFor(
  { years, places }: Population,
  name: string,
  from: number,
  to: number,
): Change | null {
  const values = places.find((place) => place.name === name)?.values
  const before = values?.[years.indexOf(from)]
  const after = values?.[years.indexOf(to)]
  if (from >= to || !before || after === undefined) return null
  return { count: after - before, percent: (after / before - 1) * 100 }
}
