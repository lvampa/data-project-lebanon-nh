import type { Official } from './types'

const monthIndex = (yearMonth: string): number => {
  const [year, month] = yearMonth.split('-').map(Number)
  return year * 12 + (month - 1)
}

// Whole months from today's month to the month the term ends. Negative once the term is over.
export function monthsLeft(termEnds: string, today: Date): number {
  return monthIndex(termEnds) - (today.getFullYear() * 12 + today.getMonth())
}

export function longMonthYear(yearMonth: string): string {
  const [year, month] = yearMonth.split('-').map(Number)
  return new Date(year, month - 1, 1).toLocaleDateString('en-US', {
    month: 'long',
    year: 'numeric',
  })
}

// How the seat was won, in a sentence.
export function howTheyGotTheSeat(official: Official): string {
  if (official.how === 'write-in') return 'Filled by write-in, name not published by the clerk'
  const race = official.race
  if (!race) return 'Elected'
  const when = longMonthYear(race.date.slice(0, 7))
  if (race.uncontested) return `Won ${when}, unopposed`
  if (race.margin === null) return `Won ${when}`
  if (race.margin === 0) return `Tied for the last seat in ${when}`
  const votes = race.margin === 1 ? 'vote' : 'votes'
  return `Won ${when} by ${race.margin.toLocaleString('en-US')} ${votes}`
}

// "Ward 2" is ward 2, and "At-large" is every ward. Any other seat belongs to no one ward.
export function wardOf(seat: string): number | 'at-large' | null {
  const ward = /^Ward (\d)/.exec(seat)
  if (ward) return Number(ward[1])
  return /at-large/i.test(seat) ? 'at-large' : null
}
