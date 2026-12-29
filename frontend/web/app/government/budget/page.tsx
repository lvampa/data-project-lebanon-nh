import type { Metadata } from 'next'
import { BudgetView } from '@/components/government'

export const metadata: Metadata = {
  title: 'City Budget - Lebanon Data Project',
  description: "The city's budget by department, from its budget books.",
}

export default function BudgetPage() {
  return <BudgetView />
}
