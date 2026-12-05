import type { Metadata } from 'next'
import { Suspense } from 'react'
import { QuestionPage } from '@/components/elections/question-page'

export const metadata: Metadata = {
  title: 'Ballot question - Lebanon Data Project',
}

export default function QuestionRoute() {
  return (
    <Suspense>
      <QuestionPage />
    </Suspense>
  )
}
