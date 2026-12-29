import type { Question, Race, WardVotes } from './types'

const WRITE_IN = 'Write-in'

const sum = (votes: WardVotes) => votes.reduce<number>((total, v) => total + (v ?? 0), 0)

export interface CandidateRow {
  name: string
  wards: WardVotes
  total: number
  writeIn: boolean
  won: boolean
}

// A race's candidates, most votes first. The unnamed write-in row is a sum of many names, so it
// goes last and cannot win. The top `seats` of the others won, except those tied with the first
// to miss out.
export function summarizeRace(race: Race) {
  const rows = race.candidates.map(([name, wards]) => ({
    name,
    wards,
    total: sum(wards),
    writeIn: name === WRITE_IN,
  }))
  const named = rows.filter((row) => !row.writeIn).sort((a, b) => b.total - a.total)
  const firstOut = named.at(race.seats)
  const ordered: CandidateRow[] = [...named, ...rows.filter((row) => row.writeIn)].map((row) => ({
    ...row,
    won:
      !row.writeIn &&
      named.slice(0, race.seats).some((winner) => winner.name === row.name) &&
      (!firstOut || row.total > firstOut.total),
  }))
  // A race with only write-ins had nobody on the ballot, which is not the same as uncontested.
  const uncontested = named.length > 0 && named.length <= race.seats
  // How far the last seat was won by: the last winner against the first loser.
  const margin = firstOut ? named[race.seats - 1].total - firstOut.total : null
  return { ordered, uncontested, margin }
}

// The share of yes votes a question needs, as words: "a majority" or "60% yes".
export const neededToPass = (threshold: number): string =>
  threshold === 0.5 ? 'a majority' : `${Math.round(threshold * 100)}% yes`

export function summarizeQuestion(question: Question) {
  const yes = sum(question.yes)
  const no = sum(question.no)
  const share = yes + no > 0 ? yes / (yes + no) : null
  // A statewide vote decides a state question, so Lebanon's votes alone pass or fail nothing.
  const threshold = question.body === 'state' ? null : question.threshold
  // A majority is more than half. A larger share, such as three fifths, passes when it is met.
  const passed =
    share === null || threshold === null
      ? null
      : threshold === 0.5
        ? share > threshold
        : share >= threshold
  return { yes, no, share, passed }
}
