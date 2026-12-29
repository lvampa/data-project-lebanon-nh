import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import * as z from 'zod/mini'
import { DataStatus, PageStatus } from '@/components/data-status'
import { clearDataFileCache, useDataFile } from '@/components/use-data-file'

function Probe() {
  const file = useDataFile<{ total: number }>('stats.json')
  if (file.status !== 'ready')
    return (
      <>
        <PageStatus states={[file]} />
        <DataStatus states={[file]} />
      </>
    )
  return <p>total {file.data.total}</p>
}

function TwoFiles() {
  const first = useDataFile<number>('a.json')
  const second = useDataFile<number>('b.json')
  if (first.status !== 'ready' || second.status !== 'ready') {
    return (
      <>
        <PageStatus states={[first, second]} />
        <DataStatus states={[first, second]} />
      </>
    )
  }
  return <p>both ready</p>
}

function ok(body: unknown) {
  return { ok: true, json: () => Promise.resolve(body) }
}

afterEach(() => {
  vi.unstubAllGlobals()
  clearDataFileCache()
})

describe('useDataFile', () => {
  it('shows the error state for a file that does not match the schema', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(ok({ total: 'many' })))
    function Checked() {
      const file = useDataFile('stats.json', { schema: z.object({ total: z.int() }) })
      if (file.status !== 'ready')
        return (
          <>
            <PageStatus states={[file]} />
            <DataStatus states={[file]} />
          </>
        )
      return <p>total {file.data.total}</p>
    }
    render(<Checked />)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })

  it('shows loading, then the data', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(ok({ total: 42 })))
    render(<Probe />)
    expect(screen.getByRole('status')).toBeInTheDocument()
    expect(await screen.findByText('total 42')).toBeInTheDocument()
    expect(fetch).toHaveBeenCalledWith('/data/stats.json', expect.anything())
  })

  it('announces a failed response, and Try again fetches again', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, status: 404 })
      .mockResolvedValueOnce(ok({ total: 7 }))
    vi.stubGlobal('fetch', fetchMock)
    render(<Probe />)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /try again/i }))
    await waitFor(() => expect(screen.getByText('total 7')).toBeInTheDocument())
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('retries every failed file with one click', async () => {
    let healed = false
    const fetchMock = vi.fn((url: string) =>
      Promise.resolve(healed ? ok(url.length) : { ok: false, status: 500 }),
    )
    vi.stubGlobal('fetch', fetchMock)
    render(<TwoFiles />)
    const retry = await screen.findByRole('button', { name: /try again/i })
    healed = true
    fireEvent.click(retry)
    expect(await screen.findByText('both ready')).toBeInTheDocument()
  })

  it('fetches a file once for two mounts', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(ok({ total: 1 })))
    const first = render(<Probe />)
    await screen.findByText('total 1')
    first.unmount()
    render(<Probe />)
    await screen.findByText('total 1')
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('fetches a file again after reload', async () => {
    function Reloader() {
      const file = useDataFile<{ total: number }>('stats.json')
      if (file.status !== 'ready')
        return (
          <>
            <PageStatus states={[file]} />
            <DataStatus states={[file]} />
          </>
        )
      return <button onClick={file.reload}>reload {file.data.total}</button>
    }
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(ok({ total: 3 })))
    render(<Reloader />)
    fireEvent.click(await screen.findByRole('button', { name: 'reload 3' }))
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2))
  })

  it('aborts a file that is not shared when the caller unmounts', async () => {
    let signal: AbortSignal | undefined
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init: RequestInit) => {
        signal = init.signal ?? undefined
        return new Promise(() => {})
      }),
    )
    function Unshared() {
      useDataFile<number>('places/a.json', { shared: false })
      return null
    }
    const view = render(<Unshared />)
    view.unmount()
    expect(signal?.aborted).toBe(true)
  })
})

describe('useDataFile with two schemas for one file', () => {
  const loose = z.object({ total: z.unknown() })
  const strict = z.object({ total: z.int() })

  function Both() {
    const first = useDataFile('stats.json', { schema: loose })
    const second = useDataFile('stats.json', { schema: strict })
    if (first.status === 'ready' && second.status === 'error') return <p>loose ok, strict failed</p>
    return (
      <>
        <PageStatus states={[first, second]} />
        <DataStatus states={[first, second]} />
      </>
    )
  }

  it('applies each caller own schema instead of the first one that asked', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(ok({ total: 'many' })))
    render(<Both />)

    expect(await screen.findByText('loose ok, strict failed')).toBeInTheDocument()
  })
})

describe('fetchDataFile', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
    vi.resetModules()
  })

  // The data URL is read when the module loads, so each case loads it again.
  async function requested(filename: string): Promise<string> {
    const fetchMock = vi.fn().mockResolvedValue(ok(null))
    vi.stubGlobal('fetch', fetchMock)
    vi.resetModules()
    const { fetchDataFile } = await import('@/lib/data')
    await fetchDataFile(filename)
    return fetchMock.mock.calls[0][0]
  }

  it('treats an empty NEXT_PUBLIC_DATA_URL as unset', async () => {
    vi.stubEnv('NEXT_PUBLIC_DATA_URL', '')
    expect(await requested('stats.json')).toBe('/data/stats.json')
  })

  it('uses NEXT_PUBLIC_DATA_URL and drops a trailing slash', async () => {
    vi.stubEnv('NEXT_PUBLIC_DATA_URL', 'https://data.example.test/releases/')
    expect(await requested('stats.json')).toBe('https://data.example.test/releases/stats.json')
  })

  it('escapes the id of a place card file', async () => {
    const { placeFile } = await import('@/lib/data')
    expect(placeFile('a b')).toBe('places/a%20b.json')
  })
})
