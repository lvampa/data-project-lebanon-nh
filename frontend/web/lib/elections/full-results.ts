import { allQuestions, questionTitle, raceAnchors, yesReach } from '@/lib/elections/questions'
import { summarizeRace } from '@/lib/elections/results'
import { cityTotals, isCounted } from '@/lib/elections/turnout'
import type { Election, ElectionKind, ElectionsFile, Question, Race } from '@/lib/elections/types'

export type Level = 'city' | 'school' | 'state' | 'county' | 'federal'

export const LEVEL_LABEL: Record<Level, string> = {
  city: 'City',
  school: 'School district',
  state: 'State',
  county: 'County',
  federal: 'Federal',
}

// What the row says happened. A state election's sheet counts Lebanon's votes only, so its
// races have a leader in Lebanon and no winner.
export type Outcome =
  | { kind: 'elected'; names: string[] }
  | { kind: 'led'; name: string }
  | { kind: 'question'; passed: boolean | null; needed: string | null }
  | { kind: 'none' }

export interface ResultRow {
  id: string
  date: string
  electionKind: ElectionKind
  type: 'race' | 'question'
  name: string
  // A primary race's party ballot.
  ballot?: string
  level: Level | null
  outcome: Outcome
  // The yes votes, or the votes of the first winner or of the leader in Lebanon.
  votes: number | null
  ofVotes: number | null
  ofRegistered: number | null
  ofResidents: number | null
  href: string
}

const COUNTY = /sheriff|county|register of/i
const FEDERAL = /congress|united states|president/i

function raceLevel(election: Election, race: Race): Level {
  if (/school/i.test(race.office)) return 'school'
  if (election.kind === 'city') return 'city'
  if (COUNTY.test(race.office)) return 'county'
  if (FEDERAL.test(race.office)) return 'federal'
  return 'state'
}

function residentsIn(population: ElectionsFile['population'], date: string): number | null {
  const year = Number(date.slice(0, 4))
  const lebanon = population.places.find((place) => place.name === 'Lebanon')?.values ?? []
  const index = population.years.findLastIndex((y, i) => y <= year && lebanon[i] != null)
  return index >= 0 ? lebanon[index] : null
}

function raceRow(
  election: Election,
  race: Race,
  anchor: string,
  population: ElectionsFile['population'],
): ResultRow {
  const { ordered } = summarizeRace(race)
  const named = ordered.filter((row) => !row.writeIn)
  const wholeVote = election.kind === 'city'
  const winners = ordered.filter((row) => row.won)
  const first = wholeVote ? winners[0] : named[0]
  const outcome: Outcome = !first
    ? { kind: 'none' }
    : wholeVote
      ? { kind: 'elected', names: winners.map((w) => w.name) }
      : { kind: 'led', name: first.name }

  // A ward race counts that ward's ballots and checklist, and there is no ward population. A
  // primary's ballots are split by party, and the file does not say how.
  const ward = /^ward (\d)/i.exec(race.office)?.[1]
  const counts =
    first && isCounted(election) && !race.ballot
      ? ward
        ? election.wards[Number(ward) - 1]
        : cityTotals(election)
      : null
  const residents = !ward && counts && first ? residentsIn(population, election.date) : null
  return {
    id: anchor,
    date: election.date,
    electionKind: election.kind,
    type: 'race',
    name: race.office,
    ballot: race.ballot,
    level: raceLevel(election, race),
    outcome,
    votes: first?.total ?? null,
    ofVotes: counts && first ? first.total / counts.ballots : null,
    ofRegistered: counts && first ? first.total / counts.checklist : null,
    ofResidents: residents && first ? first.total / residents : null,
    href: `/elections#${anchor}`,
  }
}

// A state question passes or fails on the statewide vote, so Lebanon's share needs nothing.
function neededFor({ body, threshold }: Question): string | null {
  if (body === 'state') return 'Statewide vote'
  if (threshold === null) return null
  return threshold === 0.5 ? 'Needed a majority' : `Needed ${Math.round(threshold * 100)}% yes`
}

// Every race and ballot question the clerk's sheets hold, newest election first, races before
// questions within an election.
export function allResults(data: ElectionsFile): ResultRow[] {
  const races = data.elections.flatMap((election) => {
    const list = election.races ?? []
    const anchors = raceAnchors(
      election.date,
      list.map((race) => race.office),
    )
    return list.map((race, i) => raceRow(election, race, anchors[i], data.population))
  })
  const questions = allQuestions(data).map((entry): ResultRow => {
    const reach = yesReach(entry, data.population)
    return {
      id: entry.id,
      date: entry.date,
      electionKind: entry.kind,
      type: 'question',
      name: questionTitle(entry.question),
      level: entry.question.body ?? null,
      outcome: { kind: 'question', passed: entry.passed, needed: neededFor(entry.question) },
      votes: reach.yes,
      ofVotes: reach.ofVotes,
      ofRegistered: reach.ofRegistered,
      ofResidents: reach.ofResidents,
      href: `/elections/question?id=${encodeURIComponent(entry.id)}`,
    }
  })
  const order = (row: ResultRow) => (row.type === 'race' ? 0 : 1)
  // A stable sort keeps the sheet order inside each election and type.
  return [...races, ...questions].sort(
    (a, b) => b.date.localeCompare(a.date) || order(a) - order(b),
  )
}
