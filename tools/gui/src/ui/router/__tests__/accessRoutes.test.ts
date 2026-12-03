import { describe, expect, it } from 'vitest'
import type { AccessState } from '../../../domain/schemas/access'
import { loginRedirect } from '../accessRoutes'

/**
 * Who is sent to the login page. Old behaviour: there was no login; every page rendered for anyone.
 */

const access = (over: Partial<AccessState>): AccessState => ({
  password_rule: { minimum_length: 15, maximum_length: 128, conditions: [] },
  mode: 'required', transport: 'http', authenticated: false, principal: null, client_address: null, notices: [],
  mask: null,
  sso: null,
  engagements: [],
  grants: null,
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
    expect(loginRedirect(loggedIn, '/account/tokens', '/account/tokens')).toBe(true)
    expect(loginRedirect(loggedIn, '/login', '/login')).toEqual({ path: '/' })
  })
})

describe('the page a password link leads to', () => {
  it('is open to a reader who has not logged in: it is how they come to have a password', () => {
    expect(loginRedirect(access({}), '/access/set-password', '/access/set-password#arch_pwl_x')).toBe(true)
  })

  it('is open to a reader who is logged in as well', () => {
    expect(loginRedirect(access({ authenticated: true }), '/access/set-password', '/access/set-password')).toBe(true)
  })
})

describe('a reader whose password somebody else chose', () => {
  const due = access({
    authenticated: true,
    principal: {
      id: 'usr_1', login: 'ada', display_name: null, system_administrator: false, credential: 'session',
      password_change_required: true, profile: null,
    },
  })

  it('is taken to the page that replaces it from everywhere else', () => {
    expect(loginRedirect(due, '/entities', '/entities')).toEqual({ path: '/account/password' })
    expect(loginRedirect(due, '/account/tokens', '/account/tokens')).toEqual({ path: '/account/password' })
    expect(loginRedirect(due, '/login', '/login')).toEqual({ path: '/account/password' })
  })

  it('reaches that page and the page of a password link', () => {
    expect(loginRedirect(due, '/account/password', '/account/password')).toBe(true)
    expect(loginRedirect(due, '/access/set-password', '/access/set-password')).toBe(true)
  })

  it('is not held there once the password is their own', () => {
    const own = access({ authenticated: true, principal: { ...due.principal!, password_change_required: false } })

    expect(loginRedirect(own, '/entities', '/entities')).toBe(true)
    expect(loginRedirect(own, '/account/password', '/account/password')).toBe(true)
  })
})

describe('a single-user installation', () => {
  it('has no login and no tokens: the model is reachable and the access pages lead home', () => {
    const local = access({ mode: 'none', authenticated: true })

    expect(loginRedirect(local, '/entities', '/entities')).toBe(true)
    expect(loginRedirect(local, '/login', '/login')).toEqual({ path: '/' })
    expect(loginRedirect(local, '/account/tokens', '/account/tokens')).toEqual({ path: '/' })
    expect(loginRedirect(local, '/account/password', '/account/password')).toEqual({ path: '/' })
    expect(loginRedirect(local, '/account', '/account')).toEqual({ path: '/' })
    expect(loginRedirect(local, '/access/set-password', '/access/set-password')).toEqual({ path: '/' })
  })
})

describe('an access state that could not be read', () => {
  it('holds nobody back: the page that opens says what it cannot reach', () => {
    expect(loginRedirect(null, '/entities', '/entities')).toBe(true)
    expect(loginRedirect(null, '/login', '/login')).toBe(true)
  })
})
