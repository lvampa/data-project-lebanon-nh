import { SourceNote } from '@/components/source-note'
import { CLERK_RESULTS } from '@/lib/elections/clerk'
import type { Election } from '@/lib/elections/types'

// The results sheets an election's figures come from. Without one on file, the clerk's page of
// results.
export function ElectionSource({ election, method }: { election: Election; method?: string }) {
  const sheets = (election.sources ?? []).map((s) => ({ name: s.label, href: s.source_url }))
  return <SourceNote source={sheets.length > 0 ? sheets : CLERK_RESULTS} method={method} />
}
