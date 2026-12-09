/**
 * Start a backend holding authority over the enterprise repository, with one review open, for this run; stop it
 * when the run ends. `tools/quality/review_backend.py` prints one line of JSON saying where it is and which
 * review it holds, and serves until its standard input closes.
 */
import { spawn } from 'node:child_process'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..', '..', '..')
const STARTUP_TIMEOUT_MS = 180_000
const STOP_TIMEOUT_MS = 40_000

interface Started {
  readonly base_url: string
  readonly review_id: string
  readonly gateway: string
  readonly ledger: string
  readonly vault: string
}

export default async function startBackend(): Promise<() => Promise<void>> {
  const child = spawn('uv', ['run', 'python', 'tools/quality/review_backend.py'], {
    cwd: REPO_ROOT, stdio: ['pipe', 'pipe', 'pipe'],
  })
  let said = ''
  let complained = ''
  child.stderr.on('data', (chunk: Buffer) => { complained += chunk.toString() })
  const started = await new Promise<Started>((resolveStarted, reject) => {
    const deadline = setTimeout(() => {
      child.kill('SIGKILL')
      reject(new Error(`The review backend did not start in ${STARTUP_TIMEOUT_MS / 1000}s.\n${complained}`))
    }, STARTUP_TIMEOUT_MS)
    child.stdout.on('data', (chunk: Buffer) => {
      said += chunk.toString()
      const line = said.split('\n').find((candidate) => candidate.trim().startsWith('{'))
      if (line === undefined) return
      clearTimeout(deadline)
      resolveStarted(JSON.parse(line) as Started)
    })
    child.on('exit', (code) => {
      clearTimeout(deadline)
      reject(new Error(`The review backend exited with ${code} before serving.\n${complained}`))
    })
  })
  process.env.E2E_REVIEW_ORIGIN = started.base_url
  process.env.E2E_REVIEW_ID = started.review_id
  process.env.E2E_REVIEW_GATEWAY = started.gateway
  process.env.E2E_REVIEW_LEDGER = started.ledger
  process.env.E2E_REVIEW_VAULT = started.vault
  return async () => {
    const gone = new Promise<void>((resolveGone) => { child.on('exit', () => resolveGone()) })
    child.stdin.end()
    const insisted = setTimeout(() => child.kill('SIGKILL'), STOP_TIMEOUT_MS)
    await gone
    clearTimeout(insisted)
  }
}
