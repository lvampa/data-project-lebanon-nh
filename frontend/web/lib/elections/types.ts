import type * as z from 'zod/mini'
import type {
  electionSchema,
  officialSchema,
  officialsBlockSchema,
  questionSchema,
  raceSchema,
  wardVotesSchema,
} from '@project/ui/lib/schemas'

export type ElectionKind = z.infer<typeof electionSchema>['kind']

// These shapes are the contract with the export, in shared/lib/schemas.ts.
export type WardVotes = z.infer<typeof wardVotesSchema>
export type Race = z.infer<typeof raceSchema>
export type Question = z.infer<typeof questionSchema>
export type Official = z.infer<typeof officialSchema>
export type OfficialsBlock = z.infer<typeof officialsBlockSchema>
export type QuestionBody = NonNullable<Question['body']>

// The elections themselves stay written by hand, because the pages rely on something the schema
// does not say: an election has ward counts or the reason it has none, never both. A test parses
// the data with the schema, so the two cannot drift unnoticed.

// One ward's count at one election.
export interface WardCount {
  // Names on the ward's checklist. March sheets call it "registered voters", state sheets "names
  // on checklist", and they are not quite the same count.
  checklist: number
  ballots: number
}

// One of the clerk's results sheets.
export type ElectionSheet = NonNullable<z.infer<typeof electionSchema>['sources']>[number]

export interface CountedElection {
  date: string
  kind: ElectionKind
  // Results the clerk has not yet marked final.
  preliminary?: boolean
  note?: string
  sources?: ElectionSheet[]
  // Ward 1, 2 and 3, in that order.
  wards: [WardCount, WardCount, WardCount]
  missing?: undefined
  // Published for city elections only, and left out when there are none.
  races?: Race[]
  questions?: Question[]
}

// An election on the clerk's pages with no usable turnout counts, and why.
export interface MissingElection {
  date: string
  kind: ElectionKind
  missing: string
  wards?: undefined
  note?: string
  preliminary?: boolean
  sources?: ElectionSheet[]
  races?: Race[]
  questions?: Question[]
}

export type Election = CountedElection | MissingElection

export type WardId = '1' | '2' | '3'

// The file the pipeline will write to R2.
export interface ElectionsFile {
  elections: Election[]
  // Outlines as [lng, lat] rings.
  wards: Record<WardId, [number, number][]>
  population: {
    years: number[]
    places: { name: string; values: number[] }[]
  }
}
