import type { CountedElection, Election, ElectionKind } from './types'

export const KIND_LABEL: Record<ElectionKind, string> = {
  city: 'City (March)',
  primary: 'State primary',
  general: 'State general',
  presidential: 'Presidential primary',
}

const KIND_NAME: Record<ElectionKind, string> = {
  city: 'city election',
  primary: 'state primary',
  general: 'state general election',
  presidential: 'presidential primary',
}

// Color follows the kind of election, in the brand's fixed order.
export const KIND_COLOR: Record<ElectionKind, string> = {
  general: 'var(--chart-1)',
  primary: 'var(--chart-2)',
  city: 'var(--chart-3)',
  presidential: 'var(--chart-4)',
}

export const isCounted = (election: Election): election is CountedElection =>
  election.wards !== undefined

export const electionId = (election: Election): string => `${election.date}-${election.kind}`

export const yearOf = (election: Election): string => election.date.slice(0, 4)

export function longDate(date: string): string {
  return new Date(date + 'T12:00:00').toLocaleDateString('en-US', {
    month: 'long',
    day: 'numeric',
    year: 'numeric',
  })
}

export function shortDate(date: string): string {
  return new Date(date + 'T12:00:00').toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
  })
}

export const electionName = (election: Election): string =>
  `${longDate(election.date)} ${KIND_NAME[election.kind]}`

export const pickerLabel = (election: Election): string =>
  `${KIND_LABEL[election.kind]} · ${shortDate(election.date)}`

// The picked election in one line, with its year, for a place with no year tabs beside it.
export const currentLabel = (election: Election): string => {
  const kind = KIND_LABEL[election.kind].replace(' (March)', '')
  return `${kind} · ${shortDate(election.date)}, ${yearOf(election)}`
}

export const percent = (share: number): string => (share * 100).toFixed(1) + '%'
export const count = (n: number): string => n.toLocaleString('en-US')

// Turnout is ballots cast over names on the checklist.
export function wardRates(election: CountedElection): number[] {
  return election.wards.map((ward) => ward.ballots / ward.checklist)
}

export function cityTotals(election: CountedElection) {
  const checklist = election.wards.reduce((sum, ward) => sum + ward.checklist, 0)
  const ballots = election.wards.reduce((sum, ward) => sum + ward.ballots, 0)
  return { checklist, ballots, rate: ballots / checklist }
}

// Each ward's turnout placed on 0 to 1. The scale rounds out to whole points around this election's
// lowest and highest ward, so the palest ward is never blank.
export function shading(election: CountedElection) {
  const rates = wardRates(election)
  const lo = Math.floor(Math.min(...rates) * 100 - 1) / 100
  const hi = Math.ceil(Math.max(...rates) * 100 + 1) / 100
  const t = rates.map((rate) => Math.min(1, Math.max(0, (rate - lo) / (hi - lo))))
  return { rates, lo, hi, t }
}

// The brand's sequential blues, light to dark.
export const RAMP = ['#e3ecf7', '#b6cdeb', '#7fa6d9', '#4a7fc0', '#1f4e8c', '#14335e']

export function rampColor(t: number): string {
  const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))
  const position = t * (RAMP.length - 1)
  const i = Math.min(RAMP.length - 2, Math.floor(position))
  const f = position - i
  const [a, b] = [rgb(RAMP[i]), rgb(RAMP[i + 1])]
  return 'rgb(' + a.map((v, k) => Math.round(v + (b[k] - v) * f)).join(',') + ')'
}

// The area-weighted center of a ring, for the ward's label.
export function centroid(ring: [number, number][]): [number, number] {
  let area = 0
  let cx = 0
  let cy = 0
  for (let i = 0; i < ring.length - 1; i++) {
    const [xa, ya] = ring[i]
    const [xb, yb] = ring[i + 1]
    const f = xa * yb - xb * ya
    area += f
    cx += (xa + xb) * f
    cy += (ya + yb) * f
  }
  return [cx / (3 * area), cy / (3 * area)]
}
