// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { loadAccess, mustLogIn, resetAccessForTest, useAccess } from '../useAccess'

/**
 * The page's one access state: what it says about the transport, and that logging out leaves nothing
 * of the model in the page.
 */

const stateOf = (over: Record<string, unknown>) => ({
  mode: 'required', transport: 'http', authenticated: false, principal: null, client_address: null, notices: [],
  ...over,
})

const serving = (...answers: unknown[]) => {
  const queue = [...answers]
  const fetched = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(async () => {
    const body = queue.shift()
    return new Response(body === undefined ? null : JSON.stringify(body), { status: body === undefined ? 204 : 200 })
  })
  vi.stubGlobal('fetch', fetched)
  return fetched
}

beforeEach(() => resetAccessForTest())
afterEach(() => vi.unstubAllGlobals())

describe('how the deployment is reached', () => {
  it('says the connection is unencrypted under http, and not under https', async () => {
    serving(stateOf({ transport: 'http' }))
    await loadAccess()
    expect(useAccess().unencrypted.value).toBe(true)

    resetAccessForTest()
    serving(stateOf({ transport: 'https' }))
    await loadAccess()
    expect(useAccess().unencrypted.value).toBe(false)
  })

  it('says nothing of the kind in a single-user installation, whatever the transport setting', async () => {
    serving(stateOf({ mode: 'none', authenticated: true, transport: 'http' }))
    await loadAccess()

    expect(useAccess().unencrypted.value).toBe(false)
    expect(useAccess().servesAccounts.value).toBe(false)
  })

  it('reads the state once, however many ask', async () => {
    const fetched = serving(stateOf({}))

    await Promise.all([loadAccess(), loadAccess(), loadAccess()])

    expect(fetched).toHaveBeenCalledTimes(1)
  })
})

describe('an access state that cannot be read', () => {
  it('is said to be unreadable, so the page does not wait for ever', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('network') }))

    await expect(loadAccess()).rejects.toThrow()

    expect(useAccess().unreadable.value).toBe(true)
    expect(useAccess().state.value).toBeNull()
  })
})

describe('who must log in', () => {
  it('is whoever is not authenticated where accounts are served', () => {
    expect(mustLogIn(stateOf({}) as never)).toBe(true)
    expect(mustLogIn(stateOf({ authenticated: true }) as never)).toBe(false)
    expect(mustLogIn(stateOf({ mode: 'none', authenticated: true }) as never)).toBe(false)
  })
})

describe('logging in and out', () => {
  const principal = { id: 'usr_1', login: 'owner', display_name: null, system_owner: true, credential: 'session' }

  it('holds the principal and shows an owner what happened since their last login', async () => {
    const notice = { at: 5, kind: 'owner-recovered', detail: 'A system owner was reset by OS user root.' }
    serving(stateOf({ authenticated: true, principal, notices: [notice] }))
    const access = useAccess()

    await access.signIn('owner', 'a long password')

    expect(access.principal.value?.login).toBe('owner')
    expect(access.notices.value).toEqual([notice])
    access.dismissNotices()
    expect(access.notices.value).toEqual([])
    expect((await loadAccess()).authenticated).toBe(true)
  })

  it('reloads the application at the login page, so no model content stays in the page', async () => {
    const fetched = serving(undefined)
    const assign = vi.fn()
    vi.stubGlobal('location', { ...window.location, assign })

    await useAccess().signOut()

    expect(fetched.mock.calls[0]?.[1]).toMatchObject({ method: 'DELETE' })
    expect(assign).toHaveBeenCalledWith('/login')
  })

  it('reloads even when the server could not be told', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('network') }))
    const assign = vi.fn()
    vi.stubGlobal('location', { ...window.location, assign })

    await useAccess().signOut()

    expect(assign).toHaveBeenCalledWith('/login')
  })
})
