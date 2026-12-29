// What the sample server sends for one file. A mode forces a state a page has to handle:
//   loading  never answers, so the page stays on its loading state
//   error    answers 500
//   invalid  answers JSON that fails every schema
//   empty    answers the file with no rows
//   quiet    meetings only: no meeting in the next 14 days. Sample data only, so it does
//            nothing with an export folder.
import { existsSync, readFileSync, statSync } from 'node:fs'
import path from 'node:path'
import { buildElections } from './elections'
import { buildMeetings } from './meetings'

export const MODES = ['loading', 'error', 'invalid', 'empty', 'quiet'] as const
export type Mode = (typeof MODES)[number]

export type SampleResponse = { status: number; body: string | null }

export const SAMPLE_DIR = path.resolve(import.meta.dirname, '../../sample-data')

const REPO_ROOT = path.resolve(import.meta.dirname, '../../../..')

// The folder named by SAMPLE_DATA_DIR, relative to the repo root or absolute.
export function exportDir(value: string): string {
  const dir = path.resolve(REPO_ROOT, value)
  if (!existsSync(dir) || !statSync(dir).isDirectory()) {
    throw new Error(`SAMPLE_DATA_DIR is not a folder: ${dir}`)
  }
  return dir
}

// The port `next dev` takes from its arguments or PORT, and 3000 without either.
export function nextPort(args: string[], envPort?: string): string {
  const flags = args.join(' ').match(/(?:^| )(?:--port[= ]|-p ?)(\d+)/g)
  const last = flags?.at(-1)?.match(/\d+/)?.[0]
  return last ?? envPort ?? '3000'
}

// Who may read an export folder: the dev app, and requests that name no origin, such as curl.
// The Host check stops another site that points its own name at this machine.
export function mayReadExport(
  headers: { origin?: string; host?: string },
  { appOrigin, dataHost }: { appOrigin: string; dataHost: string },
): boolean {
  const { origin, host } = headers
  return host === dataHost && (origin === undefined || origin === appOrigin)
}

// Any site can make a browser send a GET here, so with an export folder a mode takes a POST.
export function mayForce(method: string | undefined, dir?: string): boolean {
  return !dir || method === 'POST'
}

const NOT_FOUND: SampleResponse = { status: 404, body: '' }

function json(value: unknown): SampleResponse {
  return { status: 200, body: JSON.stringify(value) }
}

function readFrom(dir: string, name: string): unknown {
  const file = path.join(dir, name)
  const inside = file.startsWith(dir + path.sep)
  if (!inside || !existsSync(file) || !statSync(file).isFile()) return undefined
  return JSON.parse(readFileSync(file, 'utf8'))
}

// A file with a list inside keeps its other fields and loses its rows.
function emptied(value: unknown): unknown {
  if (Array.isArray(value)) return []
  if (value && typeof value === 'object') {
    const record = value as Record<string, unknown>
    if ('meetings' in record) return { ...record, boards: [], meetings: [] }
    if ('departments' in record) return { ...record, departments: [] }
    if ('elections' in record) {
      return {
        ...record,
        elections: [],
        population: { years: [], places: [] },
        officials: { as_of: '2026-12-22', officials: [] },
      }
    }
  }
  return []
}

// An export folder is served as it is. In the sample data, meetings are dated from today and
// elections are kept in TypeScript, and the rest are files.
function build(name: string, mode: Mode | undefined, now: Date, dir?: string): unknown {
  if (dir) return readFrom(dir, name)
  if (name === 'meetings.json') return buildMeetings(now, { quiet: mode === 'quiet' })
  if (name === 'elections.json') return buildElections()
  return readFrom(SAMPLE_DIR, name)
}

export function respond(
  name: string,
  mode: Mode | undefined,
  now: Date,
  dir?: string,
): SampleResponse {
  if (mode === 'loading') return { status: 0, body: null }
  if (mode === 'error') return { status: 500, body: '' }
  if (mode === 'invalid') return json({ sample: 'does not match any schema' })

  const value = build(name, mode, now, dir)
  if (value === undefined) return NOT_FOUND
  return json(mode === 'empty' ? emptied(value) : value)
}
