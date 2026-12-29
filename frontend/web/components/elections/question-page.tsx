'use client'
import { useSearchParams } from 'next/navigation'
import { DataStatus, PageStatus } from '@/components/data-status'
import { QuestionTop, QuestionView } from '@/components/elections/question-view'
import { useElections } from '@/components/elections/use-elections'
import type { DataState } from '@/components/use-data-file'

// The title is the question, so it waits with the page. The link back and the eyebrow are
// where the loaded page has them.
export function QuestionLoading({ states }: { states: DataState<unknown>[] }) {
  return (
    <div className="flex flex-col gap-8">
      <PageStatus states={states} />
      <header>
        <QuestionTop />
      </header>
      <DataStatus states={states} className="min-h-150" />
    </div>
  )
}

// The question in `?id=`. The site is a static export, so there is no route for each question.
export function QuestionPage() {
  const id = useSearchParams().get('id')
  const file = useElections()
  if (file.status !== 'ready') return <QuestionLoading states={[file]} />
  return <QuestionView id={id} data={file.data} />
}
