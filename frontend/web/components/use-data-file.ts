'use client'
import { useEffect, useState } from 'react'
import type * as z from 'zod/mini'
import { fetchDataFile } from '@/lib/data'

// `reload` fetches the file again, for a caller that finds it unusable after it arrived.
export type DataState<T> =
  | { status: 'loading' }
  | { status: 'error'; retry: () => void }
  | { status: 'ready'; data: T; reload: () => void }

// The same state with its data passed through `to` once it is ready.
export function mapData<T, U>(state: DataState<T>, to: (data: T) => U): DataState<U> {
  return state.status === 'ready' ? { ...state, data: to(state.data) } : state
}

// Each file is fetched once per page load for each schema that reads it, so moving between
// pages does not download and parse it again, and a caller's own schema is always applied. A
// failed fetch is dropped, so Try again asks the host again.
const NO_SCHEMA = {}
const loads = new Map<string, Map<object, Promise<unknown>>>()

function loadOnce<T>(filename: string, schema?: z.ZodMiniType<T>): Promise<T> {
  const bySchema = loads.get(filename) ?? new Map<object, Promise<unknown>>()
  loads.set(filename, bySchema)
  const key = schema ?? NO_SCHEMA
  let load = bySchema.get(key) as Promise<T> | undefined
  if (!load) {
    // The load is shared, so no single page's unmount can abort it.
    load = fetchDataFile<T>(filename, { schema })
    bySchema.set(key, load)
    load.catch(() => bySchema.delete(key))
  }
  return load
}

export function clearDataFileCache(): void {
  loads.clear()
}

// One exported JSON file, fetched in the browser when the page mounts. A null filename fetches
// nothing and stays loading. A file with `shared: false` is not kept, and its fetch is aborted
// when the caller moves on, which suits many small files such as place cards. A file that does
// not match `schema` is an error, like a failed fetch.
export function useDataFile<T>(
  filename: string | null,
  { shared = true, schema }: { shared?: boolean; schema?: z.ZodMiniType<T> } = {},
): DataState<T> {
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<{
    key: string
    value: { ok: true; data: T } | { ok: false }
  } | null>(null)

  // A new file or attempt is a new key, so the old result is never shown for it.
  const key = `${filename}:${attempt}`

  useEffect(() => {
    if (filename === null) return
    let current = true
    const controller = shared ? null : new AbortController()
    const load = controller
      ? fetchDataFile<T>(filename, { signal: controller.signal, schema })
      : loadOnce<T>(filename, schema)
    load
      .then((data) => current && setResult({ key, value: { ok: true, data } }))
      .catch(() => current && setResult({ key, value: { ok: false } }))
    return () => {
      current = false
      controller?.abort()
    }
  }, [filename, key, shared, schema])

  if (result?.key !== key) return { status: 'loading' }
  const reload = () => {
    if (filename !== null) loads.delete(filename)
    setAttempt((n) => n + 1)
  }
  if (!result.value.ok) return { status: 'error', retry: reload }
  return { status: 'ready', data: result.value.data, reload }
}
