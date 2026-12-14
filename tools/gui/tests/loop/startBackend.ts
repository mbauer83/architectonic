/**
 * Start a scratch deployment of the self-model for this run, and stop it when the run ends.
 * `tools/quality/self_model_backend.py` prints one line of JSON saying where it is, serves until it is sent
 * SIGTERM, and removes its scratch root on the way out.
 */
import { spawn } from 'node:child_process'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..', '..', '..')
const STARTUP_TIMEOUT_MS = 300_000
const STOP_TIMEOUT_MS = 40_000

export default async function startBackend(): Promise<() => Promise<void>> {
  // A deployment already serving — one started by hand to iterate on the spec — is used as it is.
  if (process.env.E2E_LOOP_ORIGIN) return async () => {}
  const child = spawn('uv', ['run', 'python', 'tools/quality/self_model_backend.py'], {
    cwd: REPO_ROOT, stdio: ['ignore', 'pipe', 'pipe'],
  })
  let said = ''
  let complained = ''
  child.stderr.on('data', (chunk: Buffer) => { complained += chunk.toString() })
  const baseUrl = await new Promise<string>((resolveStarted, reject) => {
    const deadline = setTimeout(() => {
      child.kill('SIGKILL')
      reject(new Error(`The scratch backend did not start in ${STARTUP_TIMEOUT_MS / 1000}s.\n${complained}`))
    }, STARTUP_TIMEOUT_MS)
    child.stdout.on('data', (chunk: Buffer) => {
      said += chunk.toString()
      const line = said.split('\n').find((candidate) => candidate.trim().startsWith('{'))
      if (line === undefined) return
      clearTimeout(deadline)
      resolveStarted((JSON.parse(line) as { base_url: string }).base_url)
    })
    child.on('exit', (code) => {
      clearTimeout(deadline)
      reject(new Error(`The scratch backend exited with ${code} before serving.\n${complained}`))
    })
  })
  process.env.E2E_LOOP_ORIGIN = baseUrl
  return async () => {
    const gone = new Promise<void>((resolveGone) => { child.on('exit', () => resolveGone()) })
    child.kill('SIGTERM')
    const insisted = setTimeout(() => child.kill('SIGKILL'), STOP_TIMEOUT_MS)
    await gone
    clearTimeout(insisted)
  }
}
