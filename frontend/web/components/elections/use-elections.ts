import type * as z from 'zod/mini'
import { electionsFileSchema } from '@project/ui/lib/schemas'
import { useDataFile, type DataState } from '@/components/use-data-file'
import { DATA_FILES } from '@/lib/data'
import type { ElectionsFile, OfficialsBlock } from '@/lib/elections/types'

export type ElectionsExport = ElectionsFile & { officials?: OfficialsBlock }

// The hand-written types say more than the schema can: an election has ward counts or the
// reason it has none.
const schema = electionsFileSchema as unknown as z.ZodMiniType<ElectionsExport>

// elections.json, which the elections, officials, question and population pages all read.
export function useElections(): DataState<ElectionsExport> {
  return useDataFile(DATA_FILES.elections, { schema })
}
