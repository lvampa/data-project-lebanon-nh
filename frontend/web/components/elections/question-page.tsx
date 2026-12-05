'use client'
import { useSearchParams } from 'next/navigation'
import { QuestionView } from '@/components/elections/question-view'
import { getElectionsData } from '@/lib/elections'

// The question in `?id=`. The site is a static export, so there is no route for each question.
export function QuestionPage() {
  return <QuestionView id={useSearchParams().get('id')} data={getElectionsData()} />
}
