// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { can, loadAccess, mustLogIn, resetAccessForTest, useAccess, useCan } from '../useAccess'
import { STORAGE_KEYS } from '../../lib/applicationStorage'

/**
 * The page's one access state: what it says about the transport, and that logging out leaves nothing
 * of the model in the page.
 */

const stateOf = (over: Record<string, unknown>) => ({
  password_rule: { minimum_length: 15, maximum_length: 128, conditions: [] },
  mode: 'required', transport: 'http', authenticated: false, principal: null, client_address: null, notices: [],
  mask: null,
  sso: null,
  engagements: [],
  grants: null,
  engagement: null,
  ...over,
})

const serving = (...answers: unknown[]) => {
  const queue = [...answers]
  const fetched = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(() => {
    const body = queue.shift()
    const status = body === undefined ? 204 : 200
    return Promise.resolve(new Response(body === undefined ? null : JSON.stringify(body), { status }))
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
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('network'))))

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
  const principal = { id: 'usr_1', login: 'owner', display_name: null, system_administrator: true, credential: 'session', password_change_required: false, profile: null }

  it('holds the principal and shows an owner what happened since their last login', async () => {
    const notice = { at: 5, kind: 'administrator-recovered', detail: 'A system administrator was reset by OS user root.' }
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
    expect(assign).toHaveBeenCalledWith('/login?reason=signed-out')
  })

  it('forgets what the reader worked on in this browser, and keeps their preferences and what another page wrote', async () => {
    serving(undefined)
    vi.stubGlobal('location', { ...window.location, assign: vi.fn() })
    localStorage.setItem(STORAGE_KEYS.syncStatusCache, '{"status":"clean"}')
    localStorage.setItem(STORAGE_KEYS.groupModelProject, 'secret-project')
    sessionStorage.setItem(STORAGE_KEYS.diagramReturn, '{"diagramId":"DIA@1.x"}')
    localStorage.setItem(STORAGE_KEYS.themePreference, 'dark')
    localStorage.setItem('another-page-on-this-origin', 'kept')

    await useAccess().signOut()

    expect(localStorage.getItem(STORAGE_KEYS.syncStatusCache)).toBeNull()
    expect(localStorage.getItem(STORAGE_KEYS.groupModelProject)).toBeNull()
    expect(sessionStorage.getItem(STORAGE_KEYS.diagramReturn)).toBeNull()
    expect(localStorage.getItem(STORAGE_KEYS.themePreference)).toBe('dark')
    expect(localStorage.getItem('another-page-on-this-origin')).toBe('kept')
    localStorage.clear()
  })

  it('reloads even when the server could not be told', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('network'))))
    const assign = vi.fn()
    vi.stubGlobal('location', { ...window.location, assign })

    await useAccess().signOut()

    expect(assign).toHaveBeenCalledWith('/login?reason=signed-out')
  })
})

describe('what the page offers', () => {
  const cell = (over: Record<string, unknown>) => ({
    repository: 'ENG-A', space: null, kind: 'entity', type: '', read: true, write: false, ...over,
  })
  const here = { repository: 'ENG-A', kind: 'entity' }

  it('offers nothing before the access state has been read', () => {
    expect(can('read', here)).toBe(false)
    expect(can('write', here)).toBe(false)
  })

  it("follows the server's mask cell by cell", async () => {
    serving(stateOf({ authenticated: true, mask: { version: 'v1', cells: [cell({}), cell({ kind: 'diagram', write: true })] } }))
    await loadAccess()

    expect(can('read', here)).toBe(true)
    expect(can('write', here)).toBe(false)
    expect(can('write', { repository: 'ENG-A', kind: 'diagram' })).toBe(true)
  })

  it('offers nothing at a place the mask does not name', async () => {
    serving(stateOf({ authenticated: true, mask: { version: 'v1', cells: [cell({})] } }))
    await loadAccess()

    expect(can('read', { repository: 'ENG-A', kind: 'document' })).toBe(false)
    expect(can('read', { repository: 'ENG-A', space: 'payments', kind: 'entity' })).toBe(false)
    expect(can('read', { repository: 'enterprise', kind: 'entity' })).toBe(false)
  })

  it('is a value that follows a later reading', async () => {
    const offered = useCan('write', () => here)
    expect(offered.value).toBe(false)

    serving(stateOf({ authenticated: true, mask: { version: 'v1', cells: [cell({ write: true })] } }))
    await loadAccess()

    expect(offered.value).toBe(true)
  })
})
