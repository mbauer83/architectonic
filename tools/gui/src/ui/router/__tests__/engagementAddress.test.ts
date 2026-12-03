import { describe, expect, it, vi } from 'vitest'
import type { AccessState } from '../../../domain/schemas/access'
import { addressIn, engagementRedirect, navigationFrom, offersAChoice } from '../engagementAddress'

/**
 * Where a reader is taken when the page's address names no engagement, and whether they are offered a
 * choice of engagement at all.
 */

const stateOf = (over: Partial<AccessState>): AccessState => ({
  password_rule: { minimum_length: 15, maximum_length: 128, conditions: [] },
  mode: 'required', transport: 'https', authenticated: true, principal: null, client_address: null,
  notices: [], mask: null, sso: null, engagements: [], grants: null, engagement: null, ...over,
})

describe('a page whose address names no engagement', () => {
  it('goes to the same page of the first engagement the reader may open, where several are served', () => {
    const access = stateOf({ engagements: ['ENG-B', 'ENG-C'], engagement: null })
    expect(engagementRedirect(access, '/entities?domain=application')).toBe('/e/ENG-B/entities?domain=application')
  })

  it('stays where the backend serves one engagement, which the plain address means', () => {
    expect(engagementRedirect(stateOf({ engagements: ['ENG-A'], engagement: 'ENG-A' }), '/entities')).toBeNull()
  })

  it('stays for a reader who is not logged in', () => {
    const nobody = stateOf({ authenticated: false, engagements: ['ENG-B'], engagement: null })
    expect(engagementRedirect(nobody, '/entities')).toBeNull()
  })

  it('stays where the reader may open none, or nothing is known yet', () => {
    expect(engagementRedirect(stateOf({ engagements: [], engagement: null }), '/entities')).toBeNull()
    expect(engagementRedirect(null, '/entities')).toBeNull()
  })
})

describe('a navigation', () => {
  const to = { path: '/entities', fullPath: '/entities?domain=application' }

  it('leaves for the first engagement, and does not go on, where the address names none of several', () => {
    const leave = vi.fn<(address: string) => void>()

    const outcome = navigationFrom(stateOf({ engagements: ['ENG-B', 'ENG-C'] }), to, leave)

    expect(outcome).toBe(false)
    expect(leave).toHaveBeenCalledWith('/e/ENG-B/entities?domain=application')
  })

  it('goes on, by the login rule, where the page is in an engagement', () => {
    const leave = vi.fn<(address: string) => void>()

    expect(navigationFrom(stateOf({ engagements: ['ENG-A', 'ENG-B'], engagement: 'ENG-A' }), to, leave)).toBe(true)
    expect(leave).not.toHaveBeenCalled()
  })

  it('sends a reader who must log in to the login page, not to an engagement', () => {
    const leave = vi.fn<(address: string) => void>()
    const nobody = stateOf({ authenticated: false, engagements: [] })

    expect(navigationFrom(nobody, to, leave)).toEqual({ path: '/login', query: { next: to.fullPath } })
    expect(leave).not.toHaveBeenCalled()
  })
})

describe('a page in an engagement', () => {
  it('stays there', () => {
    expect(engagementRedirect(stateOf({ engagements: ['ENG-A', 'ENG-B'], engagement: 'ENG-B' }), '/')).toBeNull()
  })
})

describe('the choice of engagement', () => {
  it('is offered where the reader may open more than one', () => {
    expect(offersAChoice(stateOf({ engagements: ['ENG-A', 'ENG-B'], engagement: 'ENG-A' }))).toBe(true)
  })

  it('is not offered on an installation with one engagement, or before anything is known', () => {
    expect(offersAChoice(stateOf({ engagements: ['ENG-A'], engagement: 'ENG-A' }))).toBe(false)
    expect(offersAChoice(null)).toBe(false)
  })

  it('leads to an address under the engagement chosen', () => {
    expect(addressIn('ENG-B', '/')).toBe('/e/ENG-B/')
    expect(addressIn('ENG-B', 'entities')).toBe('/e/ENG-B/entities')
  })
})
