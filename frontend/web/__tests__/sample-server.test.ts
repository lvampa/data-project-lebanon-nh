import { describe, expect, it } from 'vitest'
import { buildMeetings, type MeetingsFile } from '../scripts/sample/meetings'
import {
  exportDir,
  respond,
  SAMPLE_DIR,
  mayForce,
  mayReadExport,
  nextPort,
} from '../scripts/sample/respond'

const NOW = new Date('2026-12-22T11:00:00Z')
const DAY_MS = 24 * 60 * 60 * 1000

const within14Days = (stamp: string | null): boolean => {
  if (!stamp) return false
  const days = (Date.parse(`${stamp}Z`) - NOW.getTime()) / DAY_MS
  return days >= 0 && days <= 14
}

function body(name: string, mode?: Parameters<typeof respond>[1]): unknown {
  return JSON.parse(respond(name, mode, NOW).body ?? 'null')
}

describe('sample meetings', () => {
  const file = buildMeetings(NOW)

  it('joins every meeting to a board slug', () => {
    const slugs = new Set(file.boards.map((board) => board.slug))
    for (const meeting of file.meetings) {
      for (const slug of meeting.boards) expect(slugs.has(slug)).toBe(true)
    }
  })

  it('has meetings in the next 14 days, and none when quiet', () => {
    expect(file.meetings.some((m) => within14Days(m.starts_at))).toBe(true)
    const quiet = buildMeetings(NOW, { quiet: true })
    expect(quiet.meetings.some((m) => within14Days(m.starts_at))).toBe(false)
  })

  it('covers the cases a page has to handle', () => {
    const statuses = new Set(file.meetings.map((m) => m.status))
    expect(statuses).toEqual(new Set(['Scheduled', 'Cancelled', 'Held', null]))
    expect(file.meetings.some((m) => m.starts_at === null)).toBe(true)
    expect(file.meetings.some((m) => m.title === null)).toBe(true)
    expect(file.meetings.some((m) => m.location === null)).toBe(true)
    expect(file.meetings.some((m) => m.boards.length === 2)).toBe(true)
    expect(file.meetings.some((m) => m.has.length === 0)).toBe(true)
  })

  it('writes starts_at with no offset', () => {
    for (const m of file.meetings) {
      if (m.starts_at) expect(m.starts_at).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$/)
    }
  })

  it('has a board quiet for 14 days and a board with one year', () => {
    const days = (date: string | null) => (NOW.getTime() - Date.parse(date ?? '')) / DAY_MS
    expect(file.boards.some((b) => b.last_held && days(b.last_held) > 14)).toBe(true)
    expect(file.boards.some((b) => Object.keys(b.held_by_year).length === 1)).toBe(true)
  })
})

describe('sample budgets', () => {
  interface Budgets {
    years: number[]
    sources: { fiscal_year: number }[]
    departments: {
      kind: string
      amounts: Record<string, { amount: number; basis: string; source: number } | null>
    }[]
  }
  const budgets = body('budgets.json') as Budgets

  it('leaves the unparsed years null and joins each figure to a source', () => {
    const fiscalYears = new Set(budgets.sources.map((s) => s.fiscal_year))
    for (const department of budgets.departments) {
      expect(department.amounts['2023']).toBeNull()
      expect(department.amounts['2024']).toBeNull()
      for (const figure of Object.values(department.amounts)) {
        if (figure) expect(fiscalYears.has(figure.source)).toBe(true)
      }
    }
  })

  it('has both kinds, a new department and one that drops to zero', () => {
    const kinds = new Set(budgets.departments.map((d) => d.kind))
    expect(kinds).toEqual(new Set(['spending', 'revenue']))
    expect(budgets.departments.some((d) => d.amounts['2025'] === null)).toBe(true)
    expect(budgets.departments.some((d) => d.amounts['2026']?.amount === 0)).toBe(true)
  })
})

describe('sample server modes', () => {
  it('never answers when loading', () => {
    expect(respond('staff.json', 'loading', NOW).body).toBeNull()
  })

  it('fails with a 500 on error', () => {
    expect(respond('staff.json', 'error', NOW).status).toBe(500)
  })

  it('sends a file that fails its schema when invalid', () => {
    expect(body('staff.json', 'invalid')).toEqual({ sample: 'does not match any schema' })
  })

  it('empties a list file, and the rows of meetings and budgets', () => {
    expect(body('staff.json', 'empty')).toEqual([])
    const meetings = body('meetings.json', 'empty') as MeetingsFile
    expect(meetings.meetings).toEqual([])
    expect(meetings.boards).toEqual([])
    const budgets = body('budgets.json', 'empty') as { departments: unknown[]; funds: unknown[] }
    expect(budgets.departments).toEqual([])
    expect(budgets.funds.length).toBeGreaterThan(0)
  })

  it('answers 404 for a missing file and for a path outside the folder', () => {
    expect(respond('nope.json', undefined, NOW).status).toBe(404)
    expect(respond('../package.json', undefined, NOW).status).toBe(404)
  })
})

describe('serving an export folder', () => {
  // Any folder of JSON files will do, and the sample files are one.
  const dir = exportDir(SAMPLE_DIR)

  it('reads every file from the folder, so nothing is made up for a missing one', () => {
    expect(respond('staff.json', undefined, NOW, dir).status).toBe(200)
    expect(respond('meetings.json', undefined, NOW, dir).status).toBe(404)
    expect(respond('../package.json', undefined, NOW, dir).status).toBe(404)
  })

  it('still forces a mode', () => {
    expect(respond('staff.json', 'error', NOW, dir).status).toBe(500)
    expect(JSON.parse(respond('staff.json', 'empty', NOW, dir).body ?? 'null')).toEqual([])
  })

  it('takes a path from the repo root, and refuses one that is not a folder', () => {
    expect(exportDir('frontend/web/sample-data')).toBe(SAMPLE_DIR)
    expect(() => exportDir('no-such-folder')).toThrow(/SAMPLE_DATA_DIR is not a folder/)
    expect(() => exportDir('AGENTS.md')).toThrow(/SAMPLE_DATA_DIR is not a folder/)
  })
})

describe('who may read an export folder', () => {
  const readers = { appOrigin: 'http://localhost:3000', dataHost: 'localhost:4010' }
  const host = 'localhost:4010'

  it('lets the dev app and a request with no origin read it', () => {
    expect(mayReadExport({ host, origin: 'http://localhost:3000' }, readers)).toBe(true)
    expect(mayReadExport({ host }, readers)).toBe(true)
  })

  it.each(['https://example.org', 'http://localhost:3001', 'http://127.0.0.1:3000', 'null'])(
    'refuses the origin %s',
    (origin) => {
      expect(mayReadExport({ host, origin }, readers)).toBe(false)
    },
  )

  it('refuses another name for this machine', () => {
    expect(mayReadExport({ host: 'example.org:4010' }, readers)).toBe(false)
    expect(mayReadExport({}, readers)).toBe(false)
  })

  it('takes the app port from the next arguments, then PORT, then 3000', () => {
    expect(nextPort(['-p', '3005'])).toBe('3005')
    expect(nextPort(['-p3005'])).toBe('3005')
    expect(nextPort(['--port', '3005'], '3100')).toBe('3005')
    expect(nextPort(['--turbo', '--port=3005'])).toBe('3005')
    expect(nextPort([], '3100')).toBe('3100')
    expect(nextPort([])).toBe('3000')
  })
})

describe('forcing a mode', () => {
  it('takes any method with the sample files, and only a POST with an export', () => {
    expect(mayForce('GET')).toBe(true)
    expect(mayForce('POST', '/export')).toBe(true)
    expect(mayForce('GET', '/export')).toBe(false)
    expect(mayForce('HEAD', '/export')).toBe(false)
  })
})
