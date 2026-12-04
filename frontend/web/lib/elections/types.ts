export type ElectionKind = 'city' | 'primary' | 'general' | 'presidential'

// Votes in Ward 1, 2 and 3. A ward the race was not on is null, not 0 votes.
export type WardVotes = [number | null, number | null, number | null]

export interface Race {
  office: string
  seats: number
  term: string
  // Candidate name and votes. The sheets' unnamed write-in row is spelled "Write-in".
  candidates: [string, WardVotes][]
}

export interface Question {
  name: string
  // The wording is not in the sheets.
  text: string | null
  // The share of yes votes needed, when the sheet says.
  threshold: number | null
  yes: WardVotes
  no: WardVotes
}

// One ward's count at one election.
export interface WardCount {
  // Names on the ward's checklist. March sheets call it "registered voters", state sheets "names
  // on checklist", and they are not quite the same count.
  checklist: number
  ballots: number
}

export interface CountedElection {
  date: string
  kind: ElectionKind
  // Results the clerk has not yet marked final.
  preliminary?: boolean
  note?: string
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
  note?: undefined
  preliminary?: undefined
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
