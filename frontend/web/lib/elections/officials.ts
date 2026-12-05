import type { Official } from './types'

const monthIndex = (yearMonth: string): number => {
  const [year, month] = yearMonth.split('-').map(Number)
  return year * 12 + (month - 1)
}

// Whole months from today's month to the month the term ends. Negative once the term is over.
export function monthsLeft(termEnds: string, today: Date): number {
  return monthIndex(termEnds) - (today.getFullYear() * 12 + today.getMonth())
}

export function monthYear(yearMonth: string): string {
  const [year, month] = yearMonth.split('-').map(Number)
  return new Date(year, month - 1, 1).toLocaleDateString('en-US', {
    month: 'short',
    year: 'numeric',
  })
}

export function longMonthYear(yearMonth: string): string {
  const [year, month] = yearMonth.split('-').map(Number)
  return new Date(year, month - 1, 1).toLocaleDateString('en-US', {
    month: 'long',
    year: 'numeric',
  })
}

// How the seat was filled, in a sentence.
export function howTheyGotTheSeat(official: Official): string {
  const since = official.since ? monthYear(official.since) : null
  switch (official.how) {
    case 'vacant':
      return since ? `Vacant since ${since}` : 'Vacant'
    case 'write-in':
      return 'Filled by write-in, name not published by the clerk'
    case 'appointed':
      return since ? `Appointed ${since} (not elected)` : 'Appointed (not elected)'
    case 'elected': {
      const race = official.race
      if (!race) return 'Elected'
      const when = longMonthYear(race.date.slice(0, 7))
      if (race.uncontested) return `Won ${when}, unopposed`
      if (race.margin) return `Won ${when} by ${race.margin.toLocaleString('en-US')} votes`
      return `Won ${when}`
    }
  }
}

// "Ward 2" is ward 2, and "At-large" is every ward. Any other seat belongs to no one ward.
export function wardOf(seat: string): number | 'at-large' | null {
  const ward = /^Ward (\d)/.exec(seat)
  if (ward) return Number(ward[1])
  return /at-large/i.test(seat) ? 'at-large' : null
}
