import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { clearDataFileCache } from '@/components/use-data-file'
import { GovernmentIndex } from '@/components/government'
import { respond } from '../scripts/sample/respond'

// 2026-12-22, 6 a.m. in Lebanon.
const NOW = new Date('2026-12-22T11:00:00Z')

function serveSamples(edit: (name: string, body: unknown) => unknown = (_name, body) => body) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const name = url.split('/').at(-1) as string
      const body = JSON.parse(respond(name, undefined, NOW).body ?? 'null')
      return { ok: true, status: 200, json: async () => edit(name, body) }
    }),
  )
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(NOW)
  clearDataFileCache()
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('the Government index', () => {
  it('leads each card with a fact and links its source', async () => {
    serveSamples()
    render(<GovernmentIndex />)
    // The cancelled meeting comes first in the sample, and is passed over.
    expect(await screen.findByText('Monday, December 28, 6:30 PM')).toBeInTheDocument()
    expect(screen.getByText('Next meeting: Planning Board')).toBeInTheDocument()
    expect(await screen.findByText('$35,045,251')).toBeInTheDocument()
    expect(await screen.findByText(/people listed/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Govinity' })).toHaveAttribute(
      'href',
      'https://public.govinity.com/portal/lebanonnh',
    )
    expect(screen.getByRole('link', { name: 'City Budget' })).toHaveAttribute(
      'href',
      '/government/budget',
    )
  })

  it('gives no next meeting from a stale list', async () => {
    serveSamples((name, body) =>
      name === 'meetings.json'
        ? { ...(body as object), generated_at: '2026-12-01T11:00:00+00:00' }
        : body,
    )
    render(<GovernmentIndex />)
    await screen.findByText('$35,045,251')
    expect(screen.queryByText(/Next meeting/)).not.toBeInTheDocument()
    expect(screen.getByText(/When the boards meet next/)).toBeInTheDocument()
  })

  it('keeps every card and its description when the files do not load', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => ({ ok: false, status: 500 })),
    )
    render(<GovernmentIndex />)
    for (const name of ['Board Meetings', 'City Budget', 'City Staff', 'Elected Officials']) {
      expect(screen.getByRole('link', { name })).toBeInTheDocument()
    }
  })
})
