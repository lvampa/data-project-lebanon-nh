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

export type Election = z.infer<typeof electionSchema>

// An election on the clerk's pages with no usable turnout counts, and why.
export type MissingElection = Extract<Election, { missing: string }>
export type CountedElection = Exclude<Election, MissingElection>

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
