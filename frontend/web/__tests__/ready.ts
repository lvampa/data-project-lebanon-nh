import type { DataState } from '@/components/use-data-file'

// A file that has arrived, for a component that takes the state of one.
export function ready<T>(data: T): DataState<T> {
  return { status: 'ready', data, reload: () => {} }
}
