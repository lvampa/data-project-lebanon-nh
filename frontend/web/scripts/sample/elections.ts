// elections.json as the sample server answers for it: real public results, made-up officials
// and made-up ballot questions.
import type { Election } from '../../lib/elections/types'
import { ELECTIONS_DATA } from './elections-data'
import { OFFICIALS_STUB } from './officials-stub'
import { SAMPLE_QUESTIONS } from './questions-stub'

// Each made-up question gets an election of its own with no ward counts, so it stays out of
// the turnout charts.
const sampleElections: Election[] = SAMPLE_QUESTIONS.map(({ date, question }) => ({
  date,
  // A state question is on the state's ballot.
  kind: question.body === 'state' ? 'general' : 'city',
  missing: 'Sample data',
  questions: [question],
}))

export const buildElections = () => ({
  ...ELECTIONS_DATA,
  elections: [...ELECTIONS_DATA.elections, ...sampleElections],
  officials: OFFICIALS_STUB,
})
