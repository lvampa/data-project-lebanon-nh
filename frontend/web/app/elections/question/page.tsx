import type { Metadata } from 'next'
import { Suspense } from 'react'
import { QuestionLoading, QuestionPage } from '@/components/elections/question-page'

export const metadata: Metadata = {
  title: 'Ballot Question - Lebanon Data Project',
}

export default function QuestionRoute() {
  return (
    <Suspense fallback={<QuestionLoading states={[]} />}>
      <QuestionPage />
    </Suspense>
  )
}
