// SAMPLE DATA. Every name and number below is made up to show the layout of the race and ballot
// question cards. Replace this file with the results the pipeline reads from the City Clerk's
// sheets. The page shows a "Sample data" badge over it until then.

export interface SampleRace {
  office: string
  seats: number
  term: string
  // Candidate name and votes in Ward 1, 2 and 3.
  candidates: [string, [number, number, number]][]
}

export interface SampleQuestion {
  name: string
  text: string | null
  // The share of yes votes needed to pass.
  threshold: number
  yes: [number, number, number]
  no: [number, number, number]
}

export const SAMPLE_RACES: SampleRace[] = [
  {
    office: 'City Council, Ward 1',
    seats: 1,
    term: '3-year term',
    candidates: [
      ['Candidate A', [212, 0, 0]],
      ['Candidate B', [168, 0, 0]],
      ['Write-in', [6, 0, 0]],
    ],
  },
  {
    office: 'City Council, At-large',
    seats: 2,
    term: '3-year term',
    candidates: [
      ['Candidate C', [190, 241, 260]],
      ['Candidate D', [175, 230, 248]],
      ['Candidate E', [160, 226, 210]],
      ['Write-in', [3, 5, 4]],
    ],
  },
  {
    office: 'City Council, Ward 2',
    seats: 1,
    term: '3-year term',
    candidates: [
      ['Candidate F', [0, 401, 0]],
      ['Write-in', [0, 9, 0]],
    ],
  },
  {
    office: 'Library Trustee',
    seats: 1,
    term: '3-year term',
    candidates: [
      ['Candidate G', [301, 398, 377]],
      ['Write-in', [2, 4, 1]],
    ],
  },
]

export const SAMPLE_QUESTIONS: SampleQuestion[] = [
  {
    name: 'Charter amendment 1',
    text: 'Shall the city charter be amended to move the date of the annual city election?',
    threshold: 0.5,
    yes: [180, 260, 240],
    no: [150, 170, 160],
  },
  {
    name: 'Charter amendment 2',
    text: null,
    threshold: 0.6,
    yes: [170, 220, 230],
    no: [160, 200, 190],
  },
]
