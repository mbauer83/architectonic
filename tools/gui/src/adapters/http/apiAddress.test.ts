// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { apiUrl, currentEngagement, engagementBase, engagementIn, withoutEngagement } from './apiAddress'
import { buildUrl } from './httpTransport'

/**
 * Every address of the backend carries the engagement the page is in, and a page at an address that
 * names none reaches the backend as it always has.
 */

const at = (path: string) => window.history.replaceState(null, '', path)

afterEach(() => at('/'))

describe('the engagement a page is in', () => {
  it('is the one its address is under', () => {
    expect(engagementIn('/e/ENG-A/entities')).toBe('ENG-A')
    expect(engagementIn('/e/ENG-A')).toBe('ENG-A')
    expect(engagementIn('/e/Billing.2026_q1/diagrams/x')).toBe('Billing.2026_q1')
  })

  it('is none for an address that names none, or names nothing an engagement can be called', () => {
    expect(engagementIn('/entities')).toBeNull()
    expect(engagementIn('/e/')).toBeNull()
    expect(engagementIn('/e/../api')).toBeNull()
    expect(engagementIn('/elsewhere/e/ENG-A/')).toBeNull()
  })

  it('is read from where the page is', () => {
    at('/e/ENG-B/entities?domain=application')
    expect(currentEngagement()).toBe('ENG-B')
    expect(engagementBase()).toBe('/e/ENG-B')
  })
})

describe('an address of the backend', () => {
  it('is under the engagement the page is in', () => {
    at('/e/ENG-B/diagrams')
    expect(apiUrl('/api/entities')).toBe('/e/ENG-B/api/entities')
    expect(apiUrl('/admin/api/access/accounts')).toBe('/e/ENG-B/admin/api/access/accounts')
    expect(new URL(buildUrl('/entities', { limit: 5 })).pathname).toBe('/e/ENG-B/api/entities')
    expect(new URL(buildUrl('/entities', undefined, true)).pathname).toBe('/e/ENG-B/admin/api/entities')
  })

  it('is the plain address where the page is in no engagement', () => {
    at('/diagrams')
    expect(apiUrl('/api/entities')).toBe('/api/entities')
    expect(new URL(buildUrl('/entities')).pathname).toBe('/api/entities')
  })

  it('is known to the backend\'s own tables without its engagement', () => {
    expect(withoutEngagement('/e/ENG-B/api/viewpoints/execute')).toBe('/api/viewpoints/execute')
    expect(withoutEngagement('/e/ENG-B')).toBe('/')
    expect(withoutEngagement('/api/entities')).toBe('/api/entities')
  })
})
