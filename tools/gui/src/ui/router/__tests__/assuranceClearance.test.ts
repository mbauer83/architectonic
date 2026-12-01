/**
 * A reader the server says is not cleared for the assurance store is kept from every assurance page and
 * shown where to ask for clearance; the page that says so is not itself an assurance page.
 */
import { describe, expect, it } from 'vitest'
import {
  ASSURANCE_BROWSE_PATH,
  ASSURANCE_CLEARANCE_PATH,
  assuranceGuard,
  assuranceRoutes,
} from '../assuranceRoutes'

describe('the assurance pages', () => {
  it('are each marked as one, except the page that asks for clearance', () => {
    const marked = assuranceRoutes.filter((route) => route.meta?.assurance === true).map((route) => route.path)
    expect(marked).toContain(ASSURANCE_BROWSE_PATH)
    expect(marked).not.toContain(ASSURANCE_CLEARANCE_PATH)
    expect(assuranceRoutes.map((route) => route.path)).toContain(ASSURANCE_CLEARANCE_PATH)
  })

  it('send a reader who is not cleared to ask for clearance', () => {
    expect(assuranceGuard(true, false)).toBe(ASSURANCE_CLEARANCE_PATH)
  })

  it('let a cleared reader through, and leave every other page alone', () => {
    expect(assuranceGuard(true, true)).toBeUndefined()
    expect(assuranceGuard(false, false)).toBeUndefined()
  })
})
