import { describe, expect, it } from 'vitest'
import type { AccessState } from '../../../domain/schemas/access'
import { loginRedirect } from '../accessRoutes'

/**
 * Who is sent to the login page. Old behaviour: there was no login; every page rendered for anyone.
 */

const access = (over: Partial<AccessState>): AccessState => ({
  mode: 'required', transport: 'http', authenticated: false, principal: null, client_address: null, notices: [],
  mask: null,
  sso: null,
  engagements: [],
  engagement: null,
  ...over,
})

describe('a deployment that serves accounts', () => {
  it('sends a reader who has not logged in to the login page, remembering where they were going', () => {
    expect(loginRedirect(access({}), '/entities', '/entities?domain=business')).toEqual({
      path: '/login', query: { next: '/entities?domain=business' },
    })
  })

  it('lets them reach the login page itself', () => {
    expect(loginRedirect(access({}), '/login', '/login')).toBe(true)
  })

  it('lets a logged-in reader through, and away from the login page', () => {
    const loggedIn = access({ authenticated: true })

    expect(loginRedirect(loggedIn, '/entities', '/entities')).toBe(true)
    expect(loginRedirect(loggedIn, '/access/tokens', '/access/tokens')).toBe(true)
    expect(loginRedirect(loggedIn, '/login', '/login')).toEqual({ path: '/' })
  })
})

describe('a single-user installation', () => {
  it('has no login and no tokens: the model is reachable and the access pages lead home', () => {
    const local = access({ mode: 'none', authenticated: true })

    expect(loginRedirect(local, '/entities', '/entities')).toBe(true)
    expect(loginRedirect(local, '/login', '/login')).toEqual({ path: '/' })
    expect(loginRedirect(local, '/access/tokens', '/access/tokens')).toEqual({ path: '/' })
  })
})

describe('an access state that could not be read', () => {
  it('holds nobody back: the page that opens says what it cannot reach', () => {
    expect(loginRedirect(null, '/entities', '/entities')).toBe(true)
    expect(loginRedirect(null, '/login', '/login')).toBe(true)
  })
})
