import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { returnPathAfterLogin } from '../returnPath'

/** The cases the backend's reading of a return path is held to as well (`safe_next`). */
const SHARED = JSON.parse(
  readFileSync(fileURLToPath(new URL('../../../../../../tests/fixtures/return_paths.json', import.meta.url)), 'utf-8'),
) as { accepted: string[], refused: string[] }

/**
 * Where the login page sends a reader afterwards. The value is read from the query string, which a
 * link from anywhere can set, so only a path of this application is followed.
 */
describe('the address a reader returns to after logging in', () => {
  it.each(['/entities', '/diagrams/ABC@1.x?tab=layout', '/access/tokens'])('is the in-app address %s', (path) => {
    expect(returnPathAfterLogin(path)).toBe(path)
  })

  it.each([
    'https://attacker.example/', '//attacker.example/', '/\\attacker.example', 'javascript:alert(1)',
    'entities', '', undefined, null, ['/entities'], 42,
  ])('is the home page for %s', (next) => {
    expect(returnPathAfterLogin(next)).toBe('/')
  })

  it.each(SHARED.accepted)('is the shared in-app address %j', (path) => {
    expect(returnPathAfterLogin(path)).toBe(path)
  })

  it.each(SHARED.refused)('is the home page for the shared case %j', (next) => {
    expect(returnPathAfterLogin(next)).toBe('/')
  })

  it('is not the login page again', () => {
    expect(returnPathAfterLogin('/login?next=/entities')).toBe('/')
  })
})
