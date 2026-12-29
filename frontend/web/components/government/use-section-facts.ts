import { useState } from 'react'
import { budgetsFileSchema, meetingsFileSchema, staffSchema } from '@project/ui/lib/schemas'
import { useDataFile } from '@/components/use-data-file'
import { budgetFact, meetingFact, staffFact, type SectionFact } from '@/lib/government/facts'
import { DATA_FILES } from '@/lib/data'

// The one fact each index card leads with, keyed by the card's link. A card whose file is not
// in yet, or did not load, keeps its description. The page it links to says what went wrong.
export function useSectionFacts(): Record<string, SectionFact | null> {
  const [now] = useState(() => new Date())
  const meetings = useDataFile(DATA_FILES.meetings, { schema: meetingsFileSchema })
  const budgets = useDataFile(DATA_FILES.budgets, { schema: budgetsFileSchema })
  const staff = useDataFile(DATA_FILES.staff, { schema: staffSchema })

  return {
    '/government/meetings': meetings.status === 'ready' ? meetingFact(meetings.data, now) : null,
    '/government/budget': budgets.status === 'ready' ? budgetFact(budgets.data) : null,
    '/government/staff': staff.status === 'ready' ? staffFact(staff.data) : null,
  }
}
