// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  AccessRefused, createToken, listTokens, logIn, logOut, markTokenAddressesSeen, readAccessState,
  readClientConfiguration, readPasswordLink, replaceOwnPassword, requestPasswordReset, revokeToken,
  setPasswordByLink,
} from './accessClient'

/** The access surface's client: what it asks for, what it decodes, and how a refusal reaches a page. */

const state = {
  password_rule: { minimum_length: 15, maximum_length: 128, conditions: [] },
  mode: 'required', transport: 'http', authenticated: true, client_address: '10.20.1.5', notices: [],
  mask: null,
  sso: null,
  engagements: [],
  grants: null,
  engagement: null,
  principal: {
    id: 'usr_1', login: 'ada', display_name: 'Ada', system_administrator: false, credential: 'session',
    password_change_required: false, profile: null,
  },
}
const token = {
  id: 'tok_1', name: 'agent', created_at: 1, expires_at: 2, revoked_at: null, last_used_at: null,
  last_address: null, used_from_a_new_address: false, addresses: [],
  scope: { engagements: ['ENG-A'], write: false, spaces: [], assurance: false, destructive: false },
}

const answer = (status: number, body?: unknown) => {
  const fetched = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(() => Promise.resolve(new Response(
    body === undefined ? null : JSON.stringify(body), { status },
  )))
  vi.stubGlobal('fetch', fetched)
  return fetched
}

afterEach(() => vi.unstubAllGlobals())

describe('the session', () => {
  it('reads the access state', async () => {
    const fetched = answer(200, state)

    expect((await readAccessState()).principal?.login).toBe('ada')
    expect(fetched.mock.calls[0]?.[0]).toBe(`${window.location.origin}/api/access/me`)
  })

  it('reads the roles the caller holds, their own and through a group', async () => {
    const held = { role: 'reader', engagement: 'ENG-A', space: 'front', expires_at: null }
    answer(200, {
      ...state,
      grants: {
        direct: [{ subject_kind: 'account', subject_id: 'usr_1', ...held }],
        through_groups: [{ subject_kind: 'group', subject_id: 'grp_1', ...held, role: 'writer', space: null }],
      },
    })

    const { grants } = await readAccessState()

    expect(grants?.direct.map(grant => [grant.role, grant.space])).toEqual([['reader', 'front']])
    expect(grants?.through_groups[0]?.subject_id).toBe('grp_1')
  })

  it('refuses a state whose roles are not in the shape the server declares', async () => {
    answer(200, { ...state, grants: { direct: [{ role: 'reader' }], through_groups: [] } })

    await expect(readAccessState()).rejects.toBeDefined()
  })

  it('logs in with a name and a password, and out again', async () => {
    const fetched = answer(200, state)
    await logIn('ada', 'a long password')
    expect(fetched.mock.calls[0]?.[1]).toMatchObject({
      method: 'POST', body: JSON.stringify({ login: 'ada', password: 'a long password' }),
    })

    const closed = answer(204)
    await logOut()
    expect(closed.mock.calls[0]).toEqual([
      `${window.location.origin}/api/access/session`, expect.objectContaining({ method: 'DELETE' }),
    ])
  })

  it("throws a refused login with the server's own words and code", async () => {
    answer(401, { detail: { code: 'unauthenticated', message: 'The name or password is not right.', request_id: 'r' } })

    await expect(logIn('ada', 'wrong')).rejects.toMatchObject({
      status: 401, code: 'unauthenticated', message: 'The name or password is not right.', field: null,
    })
  })

  it('refuses an access state of another shape instead of guessing', async () => {
    answer(200, { ...state, transport: 'carrier-pigeon' })

    await expect(readAccessState()).rejects.toThrow()
  })
})

describe("the caller's tokens", () => {
  it('lists them', async () => {
    answer(200, { items: [token], next_cursor: null, total: 1 })

    expect((await listTokens()).map((listed) => listed.name)).toEqual(['agent'])
  })

  it('makes one and hands back its text', async () => {
    const fetched = answer(201, { token: 'arch_pat_x', record: token })

    const made = await createToken({
      name: 'agent', engagements: null, spaces: ['front'], write: true, assurance: false, destructive: false, lifetime_days: 30,
    })

    expect(made.token).toBe('arch_pat_x')
    expect(JSON.parse(fetched.mock.calls[0]?.[1]?.body as string)).toEqual({
      name: 'agent', engagements: null, spaces: ['front'], write: true, assurance: false, destructive: false, lifetime_days: 30,
    })
  })

  it('names the field a refusal is about', async () => {
    answer(422, {
      detail: {
        code: 'validation_error', message: 'A token lives between 1 and 90 days.', request_id: 'r',
        details: { field_errors: [{ field: 'lifetime_days', message: 'A token lives between 1 and 90 days.' }] },
      },
    })

    const refused = await createToken({
      name: 'agent', engagements: null, spaces: [], write: false, assurance: false, destructive: false, lifetime_days: 91,
    }).catch((error: unknown) => error)

    expect(refused).toBeInstanceOf(AccessRefused)
    expect(refused).toMatchObject({ field: 'lifetime_days', code: 'validation_error' })
  })

  it('revokes one, marks its addresses seen, and reads its client configuration by id', async () => {
    const revoked = answer(204)
    await revokeToken('tok 1')
    expect(revoked.mock.calls[0]).toEqual([
      `${window.location.origin}/api/access/tokens/tok%201`, expect.objectContaining({ method: 'DELETE' }),
    ])

    const seen = answer(204)
    await markTokenAddressesSeen('tok_1')
    expect(seen.mock.calls[0]).toEqual([
      `${window.location.origin}/api/access/tokens/tok_1/addresses-seen`, expect.objectContaining({ method: 'PUT' }),
    ])

    answer(200, { snippets: [{ id: 'rest', title: 'REST', language: 'sh', text: 'curl …' }] })
    expect((await readClientConfiguration('tok_1')).map((snippet) => snippet.id)).toEqual(['rest'])
  })

  it('reports an answer that is no error envelope as what it is', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response('<html>bad gateway</html>', { status: 502, statusText: 'Bad Gateway' }))))

    await expect(listTokens()).rejects.toMatchObject({ status: 502, code: 'internal_error' })
  })
})

describe('passwords', () => {
  it("replaces the caller's own with the current one as proof", async () => {
    const fetched = answer(204)

    await replaceOwnPassword('the old one', 'the new one')

    expect(fetched.mock.calls[0]?.[0]).toBe(`${window.location.origin}/api/access/password`)
    expect(fetched.mock.calls[0]?.[1]).toMatchObject({
      method: 'PUT', body: JSON.stringify({ current: 'the old one', new: 'the new one' }),
    })
  })

  it('asks for a reset by name and learns only how the deployment delivers one', async () => {
    const fetched = answer(200, { delivery: 'mail' })

    expect(await requestPasswordReset('ada')).toBe('mail')
    expect(fetched.mock.calls[0]?.[0]).toBe(`${window.location.origin}/api/access/password-resets`)
    expect(fetched.mock.calls[0]?.[1]).toMatchObject({ method: 'POST', body: JSON.stringify({ login: 'ada' }) })
  })

  it("names a link's secret in a header, never in the address", async () => {
    const fetched = answer(200, { kind: 'invite', login: 'ada' })

    expect(await readPasswordLink('arch_pwl_secret')).toEqual({ kind: 'invite', login: 'ada' })
    const [address, init] = fetched.mock.calls[0] ?? []
    expect(address).toBe(`${window.location.origin}/api/access/password-link`)
    expect(new Headers(init?.headers).get('X-Password-Link')).toBe('arch_pwl_secret')
  })

  it('sets a password through a link, and passes a refusal on with its status', async () => {
    const fetched = answer(204)
    await setPasswordByLink('arch_pwl_secret', 'a long password')
    expect(fetched.mock.calls[0]?.[1]).toMatchObject({
      method: 'PUT', body: JSON.stringify({ link: 'arch_pwl_secret', password: 'a long password' }),
    })

    answer(404, {
      detail: { code: 'not_found', message: 'This link cannot be used.', details: null, request_id: 'req_1' },
    })
    await expect(setPasswordByLink('arch_pwl_used', 'a long password')).rejects.toMatchObject({ status: 404, code: 'not_found' })
  })
})
