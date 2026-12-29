'use client'
import type { ReactNode } from 'react'
import { OperaHouseLoader } from '@project/ui/components/site/opera-house-loader'
import { cn } from '@project/ui/lib/utils'
import { ErrorPanel } from '@/components/error-panel'
import type { DataState } from '@/components/use-data-file'

const FAILED_TITLE = 'The data did not load'

// What stands where a body goes until its files are ready. `className` reserves the body's
// height, so nothing below it moves when the body arrives. It says nothing to a screen reader:
// PageStatus does that once for the whole page.
export function DataStatus({
  states,
  className = 'py-20',
  size = 56,
}: {
  states: DataState<unknown>[]
  className?: string
  size?: number
}) {
  const failed = states.filter(isFailed)
  if (failed.length > 0) {
    return (
      <div className={cn('flex flex-col justify-center', className)}>
        <ErrorPanel
          inline
          title={FAILED_TITLE}
          message="Check your connection and try again."
          onRetry={() => failed.forEach((state) => state.retry())}
        />
      </div>
    )
  }
  return (
    <div aria-busy className={cn('flex items-center justify-center', className)}>
      <OperaHouseLoader size={size} decorative />
    </div>
  )
}

// The one announcement of a page's files, for screen readers. Each page renders it once.
export function PageStatus({ states }: { states: DataState<unknown>[] }) {
  return (
    <>
      {states.some((state) => state.status === 'loading') && (
        <p role="status" aria-label="Loading the data" className="sr-only">
          Loading the data
        </p>
      )}
      {states.some(isFailed) && (
        <p role="alert" className="sr-only">
          {FAILED_TITLE}
        </p>
      )}
    </>
  )
}

function isFailed(
  state: DataState<unknown>,
): state is Extract<DataState<unknown>, { status: 'error' }> {
  return state.status === 'error'
}

type Ready<S> = { [K in keyof S]: S[K] extends DataState<infer T> ? T : never }

// A body that renders once all of its files are ready, with their data in the order given.
export function Await<S extends DataState<unknown>[]>({
  states,
  reserve,
  size,
  children,
}: {
  states: [...S]
  reserve: string
  size?: number
  children: (data: Ready<S>) => ReactNode
}) {
  const data: unknown[] = []
  for (const state of states) {
    if (state.status !== 'ready') {
      return <DataStatus states={states} className={reserve} size={size} />
    }
    data.push(state.data)
  }
  return children(data as Ready<S>)
}

// A figure from a file inside a line of static text. It holds a fixed width until it arrives,
// so the line does not reflow. A caller drops the line if the file has no figure to give.
export function Figure({ value, className }: { value: string | null; className: string }) {
  if (value !== null) return value
  return (
    <span className={cn('inline-block', className)}>
      <span className="sr-only">loading</span>
    </span>
  )
}
