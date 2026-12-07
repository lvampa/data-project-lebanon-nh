import { summarizeQuestion } from './results'
import { SAMPLE_QUESTIONS } from './questions-stub'
import type { ElectionKind, ElectionsFile, Question, QuestionBody } from './types'

export interface QuestionEntry {
  id: string
  date: string
  kind: ElectionKind
  question: Question
  // The result, or null while the share needed to pass is not on record.
  passed: boolean | null
  sample: boolean
}

const slug = (text: string): string =>
  text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')

// The second of two things with the same name gets "-2", and so on, so no id repeats.
export function uniqueIds(ids: string[]): string[] {
  const seen = new Map<string, number>()
  return ids.map((id) => {
    const n = (seen.get(id) ?? 0) + 1
    seen.set(id, n)
    return n === 1 ? id : `${id}-${n}`
  })
}

// The sample ballots name a question by its own id. A question without one is named by its
// election, its kind when known and its heading in the clerk's sheet.
export const questionId = (date: string, question: Question): string =>
  question.id ?? [date, question.body, slug(question.name)].filter(Boolean).join('-')

export const raceAnchor = (date: string, office: string): string => `race-${date}-${slug(office)}`

// The anchor of the nth race of an election that shares an office name. The first has none.
export const raceAnchorAt = (date: string, office: string, position = 1): string =>
  position > 1 ? `${raceAnchor(date, office)}-${position}` : raceAnchor(date, office)

// The anchor of each race in an election. The clerk's sheets spell an office several ways, so
// two races can slug the same.
export const raceAnchors = (date: string, offices: string[]): string[] =>
  uniqueIds(offices.map((office) => raceAnchor(date, office)))

function entries(data: ElectionsFile, sample: boolean): QuestionEntry[] {
  const rows = sample
    ? SAMPLE_QUESTIONS.map((s) => ({
        date: s.date,
        // A state question is on the state's ballot.
        kind: (s.question.body === 'state' ? 'general' : 'city') as ElectionKind,
        question: s.question,
      }))
    : data.elections.flatMap((e) =>
        (e.questions ?? []).map((question) => ({ date: e.date, kind: e.kind, question })),
      )
  const ids = uniqueIds(rows.map((row) => questionId(row.date, row.question)))
  return rows.map((row, i) => ({
    ...row,
    id: ids[i],
    passed: summarizeQuestion(row.question).passed,
    sample,
  }))
}

// Every ballot question the clerk's sheets hold, newest first.
export const allQuestions = (data: ElectionsFile): QuestionEntry[] =>
  entries(data, false).sort((a, b) => b.date.localeCompare(a.date))

// One question by id. The placeholder questions are reachable here, to show the page's layout,
// and are never part of the list.
export const findQuestion = (data: ElectionsFile, id: string | null): QuestionEntry | undefined =>
  [...entries(data, false), ...entries(data, true)].find((e) => e.id === id)

export const BODY_LABEL: Record<QuestionBody, string> = {
  city: 'City',
  school: 'School district',
  state: 'State constitution',
}
