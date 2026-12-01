import { ELECTIONS_DATA } from './data'
import type { ElectionsFile } from './types'

// The one place the page asks for election data. It reads a module today. When the pipeline
// writes elections.json to R2, this becomes a fetch of that file, and nothing else changes.
export function getElectionsData(): ElectionsFile {
  return ELECTIONS_DATA
}
