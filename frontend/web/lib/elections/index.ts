import { ELECTIONS_DATA } from './data'
import { OFFICIALS_STUB } from './officials-stub'
import type { ElectionsFile, OfficialsBlock } from './types'

// The one place the page asks for election data. It reads a module today. When the pipeline
// writes elections.json to R2, this becomes a fetch of that file, and nothing else changes.
export function getElectionsData(): ElectionsFile {
  return ELECTIONS_DATA
}

// The officials block. It is sample data until the export writes it into elections.json, and
// this becomes a read of that file.
export function getOfficials(): OfficialsBlock {
  return OFFICIALS_STUB
}
