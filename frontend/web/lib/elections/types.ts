export type ElectionKind = 'city' | 'primary' | 'general' | 'presidential'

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
}

// An election on the clerk's pages with no usable turnout counts, and why.
export interface MissingElection {
  date: string
  kind: ElectionKind
  missing: string
  wards?: undefined
  note?: undefined
  preliminary?: undefined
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
