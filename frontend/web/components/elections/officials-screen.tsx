'use client'
import { DataStatus, PageStatus } from '@/components/data-status'
import { OfficialsFrame, OfficialsView } from './officials-view'
import { useElections } from './use-elections'

export function OfficialsScreen() {
  const file = useElections()
  const data = file.status === 'ready' ? file.data : null
  if (data?.officials && data.officials.officials.length > 0) {
    return <OfficialsView block={data.officials} elections={data.elections} />
  }
  return (
    <>
      <PageStatus states={[file]} />
      <OfficialsFrame block={null} undated={file.status !== 'loading'} notes={data === null}>
        {data ? (
          <p>No officials are published yet.</p>
        ) : (
          <DataStatus states={[file]} className="min-h-150" />
        )}
      </OfficialsFrame>
    </>
  )
}
