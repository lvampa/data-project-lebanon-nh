'use client'
import { PageStatus } from '@/components/data-status'
import { isCounted } from '@/lib/elections/turnout'
import { ElectionsHeader, ElectionsView } from './elections-view'
import { useElections } from './use-elections'

export function ElectionsScreen() {
  const file = useElections()
  const nothing = file.status === 'ready' && !file.data.elections.some(isCounted)
  return (
    <>
      <PageStatus states={[file]} />
      {nothing ? (
        <div className="flex flex-col gap-12">
          <ElectionsHeader />
          <p>No election results are published yet.</p>
        </div>
      ) : (
        <ElectionsView file={file} />
      )}
    </>
  )
}
