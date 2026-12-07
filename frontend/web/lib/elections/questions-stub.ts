// SAMPLE DATA. Every title, number and source below is made up to show the layout of a question
// page. Its name and date match no real election, and nothing in the real list links to it. Replace
// this file with the questions the export writes. The page labels it "Sample data".
import type { Question } from './types'

export const SAMPLE_QUESTIONS: { date: string; question: Question }[] = [
  {
    date: '2099-01-01',
    question: {
      stub: true,
      id: 'sample-article',
      body: 'school',
      name: 'Sample Article',
      ai_title: 'Add $400,000 to the building reserve fund',
      text: 'Placeholder: To see if the school district will vote to raise and appropriate $400,000 for the building reserve fund.',
      ai_summary: 'Placeholder: moves surplus into a reserve fund.',
      threshold: 0.5,
      threshold_source: 'ballot',
      effective: null,
      cost: { amount: 400000, funding: 'Year-end surplus', from_taxes: false },
      recommendations: [{ by: 'School Board', yes: 9, no: 0 }],
      source: { url: 'https://example.org/ballot.pdf', page: 2 },
      yes: [300, 310, 320],
      no: [100, 90, 80],
    },
  },
  {
    date: '2099-01-01',
    question: {
      stub: true,
      id: 'sample-amendment',
      body: 'state',
      name: 'Sample Constitutional Amendment',
      text: 'Placeholder: Are you in favor of amending the constitution as follows?',
      ai_title: 'Change one line of the state constitution',
      ai_summary: 'Placeholder: changes how one state office is described.',
      threshold: null,
      yes: [900, 950, 920],
      no: [300, 280, 310],
    },
  },
]
