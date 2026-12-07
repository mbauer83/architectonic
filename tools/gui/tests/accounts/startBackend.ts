/**
 * Start a backend that serves accounts for this run, and stop it when the run ends.
 *
 * `tools/quality/accounts_backend.py` builds a throwaway workspace, serves it under
 * `auth.mode: required` on a free port, creates the first system administrator the way an operator does, and
 * prints one line of JSON saying where it is. It serves until its standard input closes, so a run
 * that dies takes the backend with it. What the specs need is handed on in the environment, which the
 * workers inherit.
 */
import { spawn } from 'node:child_process'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { ACCOUNTS_HOST } from '../../playwright.accounts.config'

const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..', '..', '..')
//: The fixture builds a workspace and an index before it serves; generous, and bounded.
const STARTUP_TIMEOUT_MS = 180_000
const STOP_TIMEOUT_MS = 40_000

interface Started {
  readonly public_origin: string
  readonly login: string
  readonly password: string
  readonly engagements: readonly string[]
}

export default async function startBackend(): Promise<() => Promise<void>> {
  // The run for several engagements names a second one for the same backend to serve.
  const second = process.env.E2E_SECOND_ENGAGEMENT
  // The run of the figures pins the deployment's clock, so what they show of time is the same every re-shoot.
  const instant = process.env.E2E_FIXED_INSTANT
  const child = spawn(
    'uv', [
      'run', 'python', 'tools/quality/accounts_backend.py', '--public-host', ACCOUNTS_HOST,
      ...(second ? ['--second-engagement', second] : []),
      ...(instant ? ['--fixed-instant', instant] : []),
    ],
    { cwd: REPO_ROOT, stdio: ['pipe', 'pipe', 'pipe'] },
  )
  let said = ''
  let complained = ''
  child.stderr.on('data', (chunk: Buffer) => { complained += chunk.toString() })

  const started = await new Promise<Started>((resolveStarted, reject) => {
    const deadline = setTimeout(() => {
      child.kill('SIGKILL')
      reject(new Error(`The accounts backend did not start in ${STARTUP_TIMEOUT_MS / 1000}s.\n${complained}`))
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
      reject(new Error(`The accounts backend exited with ${code} before serving.\n${complained}`))
    })
  })

  process.env.E2E_ACCOUNTS_ORIGIN = started.public_origin
  process.env.E2E_ACCOUNTS_LOGIN = started.login
  process.env.E2E_ACCOUNTS_PASSWORD = started.password
  process.env.E2E_ACCOUNTS_ENGAGEMENTS = started.engagements.join(',')

  return async () => {
    const gone = new Promise<void>((resolveGone) => { child.on('exit', () => resolveGone()) })
    child.stdin.end()
    const insisted = setTimeout(() => child.kill('SIGKILL'), STOP_TIMEOUT_MS)
    await gone
    clearTimeout(insisted)
  }
}
