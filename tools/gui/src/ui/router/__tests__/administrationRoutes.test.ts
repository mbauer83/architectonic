import { describe, expect, it } from 'vitest'
import type { AccessState } from '../../../domain/schemas/access'
import { administrationScope } from '../../../domain/accessRoles'
import { SECTIONS, administrationRedirect, administrationRoutes, opens, sectionsFor } from '../administrationRoutes'

/** Administration opens only what the caller administers, and leads everyone else elsewhere (AH.1, X.1). */

const state = (systemAdministrator: boolean, roles: string[] = [], mode: AccessState['mode'] = 'required'): AccessState => ({
  mode, transport: 'http', authenticated: true, client_address: null, notices: [], mask: null, sso: null,
  engagements: ['ENG'], engagement: 'ENG', password_rule: { minimum_length: 15, maximum_length: 1024, conditions: [] },
  principal: {
    id: 'usr_1', login: 'ada', display_name: null, system_administrator: systemAdministrator,
    credential: 'session', password_change_required: false, profile: null,
  },
  grants: {
    direct: roles.map((role) => ({ subject_kind: 'account' as const, subject_id: 'usr_1', role, engagement: 'ENG', space: null, expires_at: null })),
    through_groups: [],
  },
})

describe('the administration area', () => {
  it('shows a system administrator every section, and an engagement admin only those of any administrator', () => {
    const everything = sectionsFor({ kind: 'deployment' }).map((entry) => entry.section)
    const engagement = sectionsFor({ kind: 'engagement', engagement: 'ENG' }).map((entry) => entry.section)

    expect(everything).toContain('accounts')
    expect(engagement).toEqual(['overview', 'groups', 'roles', 'checkAccess', 'changes'])
    expect(sectionsFor(null)).toEqual([])
    expect(opens(null, 'any')).toBe(false)
  })

  // The section holds the plain-HTTP cap and the items with no engagement.
  it('offers the assurance store to a system administrator only, never to an engagement admin or a reader', () => {
    const sections = (scope: Parameters<typeof sectionsFor>[0]) => sectionsFor(scope).map((entry) => entry.section)
    const assurance = SECTIONS.find((entry) => entry.section === 'assurance')

    expect(assurance?.group).toBe('Deployment')
    expect(sections({ kind: 'deployment' })).toContain('assurance')
    expect(sections(administrationScope(state(false, ['admin'])))).not.toContain('assurance')
    expect(sections(administrationScope(state(false, ['reader'])))).toEqual([])
    expect(administrationRedirect(state(false, ['admin']), assurance?.reach ?? 'any'))
      .toEqual({ path: '/administration' })
    expect(administrationRedirect(state(false, ['reader']), assurance?.reach ?? 'any')).toEqual({ path: '/' })
  })

  it('lets through what the caller may open, sends a section they may not to the overview, and anyone else home', () => {
    expect(administrationRedirect(state(true), 'deployment')).toBe(true)
    expect(administrationRedirect(state(false, ['admin']), 'any')).toBe(true)
    expect(administrationRedirect(state(false, ['admin']), 'deployment')).toEqual({ path: '/administration' })
    expect(administrationRedirect(state(false, ['writer']), 'any')).toEqual({ path: '/' })
    expect(administrationRedirect(state(true, [], 'none'), 'any')).toEqual({ path: '/' })
    expect(administrationRedirect(null, 'any')).toEqual({ path: '/' })
  })

  it('serves each section at its own address under one layout, guarded by what it needs', () => {
    const [layout] = administrationRoutes(() => () => true)

    expect(layout?.path).toBe('/administration')
    expect(layout?.children?.map((child) => child.path)).toContain('/administration/accounts')
    expect(layout?.children?.[0]?.path).toBe('')
  })
})
