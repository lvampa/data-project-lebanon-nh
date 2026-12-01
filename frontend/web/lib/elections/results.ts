import type { SampleQuestion, SampleRace } from './sample'

const sum = (values: number[]) => values.reduce((a, b) => a + b, 0)

export interface CandidateRow {
  name: string
  wards: [number, number, number]
  total: number
  share: number
  writeIn: boolean
  won: boolean
}

// A race's candidates, most votes first with write-ins last. The top `seats` named candidates won.
export function summarizeRace(race: SampleRace) {
  const rows = race.candidates.map(([name, wards]) => ({
    name,
    wards,
    total: sum(wards),
    writeIn: name === 'Write-in',
  }))
  const named = rows.filter((row) => !row.writeIn).sort((a, b) => b.total - a.total)
  const everyone = sum(rows.map((row) => row.total))
  const winners = new Set(named.slice(0, race.seats).map((row) => row.name))
  const ordered: CandidateRow[] = [...named, ...rows.filter((row) => row.writeIn)].map((row) => ({
    ...row,
    share: row.total / everyone,
    won: winners.has(row.name),
  }))
  const uncontested = named.length <= race.seats
  // How far the last seat was won by: the last winner against the first loser.
  const margin = uncontested
    ? null
    : {
        votes: named[race.seats - 1].total - named[race.seats].total,
        points: ((named[race.seats - 1].total - named[race.seats].total) / everyone) * 100,
      }
  return { ordered, uncontested, margin, mostVotes: Math.max(...rows.map((row) => row.total)) }
}

export function summarizeQuestion(question: SampleQuestion) {
  const yes = sum(question.yes)
  const no = sum(question.no)
  const share = yes / (yes + no)
  return {
    yes,
    no,
    share,
    passed: share > question.threshold,
    yesByWard: question.yes.map((y, i) => y / (y + question.no[i])),
  }
}
