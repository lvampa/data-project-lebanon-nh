// elections.json as the sample server answers for it: real public results, and made-up officials.
import { ELECTIONS_DATA } from './elections-data'
import { OFFICIALS_STUB } from './officials-stub'

export const buildElections = () => ({ ...ELECTIONS_DATA, officials: OFFICIALS_STUB })
