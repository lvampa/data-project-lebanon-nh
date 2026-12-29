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
  // The names on the election's checklist, or null when the sheet gives no ward counts.
  checklist: number | null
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
        wards: undefined,
      }))
    : data.elections
  return elections.flatMap(({ date, kind, questions = [], wards = [] }) => {
    const ids = questionIds(date, questions)
    const checklist = wards.length > 0 ? wards.reduce((sum, ward) => sum + ward.checklist, 0) : null
    return questions.map((question, i) => ({
      id: ids[i],
      date,
      kind,
      question,
      passed: summarizeQuestion(question).passed,
      sample,
      checklist,
    }))
  })
}

export interface YesReach {
  yes: number
  ofVotes: number | null
  ofRegistered: number | null
  ofResidents: number | null
  // The year of the population estimate used, which is the latest one before a newer election.
  residentsYear: number | null
}

// Yes votes as a share of the votes cast, the names on the checklist and Lebanon's residents.
// Residents count everyone, children too, from the estimate for the election's year or the
// latest before it.
export function yesReach(entry: QuestionEntry, population: ElectionsFile['population']): YesReach {
  const { yes, share } = summarizeQuestion(entry.question)
  const year = Number(entry.date.slice(0, 4))
  const lebanon = population.places.find((place) => place.name === 'Lebanon')?.values ?? []
  const index = population.years.findLastIndex((y, i) => y <= year && lebanon[i] != null)
  const residents = index >= 0 ? lebanon[index] : null
  return {
    yes,
    ofVotes: share,
    ofRegistered: entry.checklist ? yes / entry.checklist : null,
    ofResidents: residents ? yes / residents : null,
    residentsYear: index >= 0 ? population.years[index] : null,
  }
}

// Every ballot question the clerk's sheets hold, newest first.
export const allQuestions = (data: ElectionsFile): QuestionEntry[] =>
  entries(data, false).sort((a, b) => b.date.localeCompare(a.date))

// One question by id. The placeholder questions are reachable here, to show the page's layout,
// and are never part of the list.
export const findQuestion = (data: ElectionsFile, id: string | null): QuestionEntry | undefined =>
  [...entries(data, false), ...entries(data, true)].find((e) => e.id === id)

// The sheets print a heading in capitals, such as "ARTICLE 3". Any other name is kept.
export const questionTitle = ({ name }: Question): string =>
  name === name.toUpperCase()
    ? name.toLowerCase().replace(/(^|\s)\S/g, (start) => start.toUpperCase())
    : name

export const BODY_LABEL: Record<QuestionBody, string> = {
  city: 'City',
  school: 'School district',
  state: 'State',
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
