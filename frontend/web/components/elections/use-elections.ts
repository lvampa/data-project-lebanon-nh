import { electionsFileSchema } from '@project/ui/lib/schemas'
import { useDataFile, type DataState } from '@/components/use-data-file'
import { DATA_FILES } from '@/lib/data'
import type { ElectionsFile, OfficialsBlock } from '@/lib/elections/types'

export type ElectionsExport = ElectionsFile & { officials?: OfficialsBlock }

// elections.json, which the elections, officials, question and population pages all read.
export function useElections(): DataState<ElectionsExport> {
  return useDataFile(DATA_FILES.elections, { schema: electionsFileSchema })
}
