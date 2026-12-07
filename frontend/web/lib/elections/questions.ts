import { summarizeQuestion } from './results'
import { SAMPLE_QUESTIONS } from './questions-stub'
import type { Election, ElectionKind, ElectionsFile, Question, QuestionBody } from './types'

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

// A repeat gets "-2", "-3" and so on, skipping any id another name already took.
export function uniqueIds(ids: string[]): string[] {
  const used = new Set<string>()
  return ids.map((id) => {
    let free = id
    for (let n = 2; used.has(free); n++) free = `${id}-${n}`
    used.add(free)
    return free
  })
}

// The sample ballots name a question by its own id. A question without one is named by its
// election, its kind when known and its heading in the clerk's sheet.
export const questionId = (date: string, question: Question): string =>
  question.id ?? [date, question.body, slug(question.name)].filter(Boolean).join('-')

export const raceAnchor = (date: string, office: string): string => `race-${date}-${slug(office)}`

// The id of each question in one election. The cards and the question page both use this.
export const questionIds = (date: string, questions: Question[]): string[] =>
  uniqueIds(questions.map((question) => questionId(date, question)))

// The anchor of each race in an election. The clerk's sheets spell an office several ways, so
// two races can slug the same.
export const raceAnchors = (date: string, offices: string[]): string[] =>
  uniqueIds(offices.map((office) => raceAnchor(date, office)))

function entries(data: ElectionsFile, sample: boolean): QuestionEntry[] {
  const elections = sample
    ? SAMPLE_QUESTIONS.map((s) => ({
        date: s.date,
        // A state question is on the state's ballot.
        kind: (s.question.body === 'state' ? 'general' : 'city') as ElectionKind,
        questions: [s.question],
      }))
    : data.elections
  return elections.flatMap(({ date, kind, questions = [] }) => {
    const ids = questionIds(date, questions)
    return questions.map((question, i) => ({
      id: ids[i],
      date,
      kind,
      question,
      passed: summarizeQuestion(question).passed,
      sample,
    }))
  })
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

// The anchor of the nth race of an election with this office name, as its card has it. Without
// the race on file, it is the anchor the office name would get.
export function raceAnchorFor(
  elections: Election[],
  { date, office, position = 1 }: { date: string; office: string; position?: number },
): string {
  for (const election of elections.filter((e) => e.date === date)) {
    const offices = (election.races ?? []).map((race) => race.office)
    const anchors = raceAnchors(date, offices)
    const named = anchors.filter((_, i) => offices[i] === office)
    if (named[position - 1]) return named[position - 1]
  }
  return raceAnchor(date, office)
}
