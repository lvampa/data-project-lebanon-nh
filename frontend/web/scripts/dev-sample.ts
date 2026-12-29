// `bun run dev:sample`: next dev with the data pages reading the synthetic files in
// sample-data/. They sit outside public/, so the static build never copies them into the
// site the deploy uploads. A small server stands in for the R2 bucket.
//
// To see a page's loading, error, invalid or empty state, force a mode on a file, from the
// browser or curl, without a restart:
//   http://localhost:4010/__sample/staff.json/empty
//   http://localhost:4010/__sample/meetings.json/quiet
//   http://localhost:4010/__sample/reset
// SAMPLE_FORCE="staff.json=empty,stats.json=error" sets modes at start.
//
// SAMPLE_DATA_DIR=data/export serves a real export folder in place of the sample files.
// The URLs above then take a POST, so `curl -X POST`, and not the browser's address bar.
import { spawn } from 'node:child_process'
import { createServer } from 'node:http'
import {
  exportDir,
  mayForce,
  mayReadExport,
  MODES,
  nextPort,
  respond,
  type Mode,
} from './sample/respond'

const PORT = Number(process.env.SAMPLE_DATA_PORT ?? 4010)
const CONTROL = '/__sample/'

function readExportDir(): string | undefined {
  const value = process.env.SAMPLE_DATA_DIR
  if (!value) return undefined
  try {
    return exportDir(value)
  } catch (error) {
    process.stderr.write(`${(error as Error).message}\n`)
    process.exit(1)
  }
}
const DIR = readExportDir()

const NEXT_ARGS = process.argv.slice(2)
const NEXT_PORT = nextPort(NEXT_ARGS, process.env.PORT)
const READERS = { appOrigin: `http://localhost:${NEXT_PORT}`, dataHost: `localhost:${PORT}` }

const forced = new Map<string, Mode>()
for (const pair of (process.env.SAMPLE_FORCE ?? '').split(',').filter(Boolean)) {
  const [name, mode] = pair.split('=')
  if (MODES.includes(mode as Mode)) forced.set(name, mode as Mode)
}

function control(path: string): string {
  const rest = path.slice(CONTROL.length)
  if (rest === 'reset') {
    forced.clear()
    return 'All files back to normal.\n'
  }
  const [name, mode] = rest.split('/')
  if (!MODES.includes(mode as Mode)) return `Modes: ${MODES.join(', ')}, or reset.\n`
  forced.set(name, mode as Mode)
  return `${name} is now ${mode}.\n`
}

const server = createServer((request, response) => {
  const path = decodeURIComponent(new URL(request.url ?? '/', 'http://localhost').pathname)
  response.setHeader('Cache-Control', 'no-store')
  if (!DIR) {
    // The sample files are made up and in the public repo, so any page may read them.
    response.setHeader('Access-Control-Allow-Origin', '*')
  } else if (mayReadExport(request.headers, READERS)) {
    response.setHeader('Access-Control-Allow-Origin', READERS.appOrigin)
  } else {
    response.statusCode = 403
    response.end()
    return
  }

  if (path.startsWith(CONTROL)) {
    if (!mayForce(request.method, DIR)) {
      response.statusCode = 405
      response.end('With an export folder, send a POST.\n')
      return
    }
    response.end(control(path))
    return
  }

  const name = path.replace(/^\//, '')
  const result = respond(name, forced.get(name), new Date(), DIR)
  // A body of null is the loading mode: the request is left open on purpose.
  if (result.body === null) return
  response.statusCode = result.status
  response.setHeader('Content-Type', 'application/json')
  response.end(result.body)
})

// A real export has not been through the publish checks, so it is not offered to the network,
// and only the dev app's pages may read it from a browser.
server.listen(PORT, DIR ? 'localhost' : undefined, () => {
  process.stdout.write(`${DIR ?? 'Sample data'} on http://localhost:${PORT}\n`)
  // With the port named, next stops when it is taken. Left alone it moves to another one,
  // and the export would refuse the app.
  const pinned = DIR ? ['--port', NEXT_PORT] : []
  const next = spawn('bun', ['run', 'dev', ...NEXT_ARGS, ...pinned], {
    stdio: 'inherit',
    env: {
      ...process.env,
      NEXT_PUBLIC_DATA_URL: `http://localhost:${PORT}`,
      NEXT_PUBLIC_SAMPLE_MODE: DIR ? '0' : '1',
    },
  })
  next.on('exit', (code) => {
    server.close()
    process.exit(code ?? 0)
  })
})
