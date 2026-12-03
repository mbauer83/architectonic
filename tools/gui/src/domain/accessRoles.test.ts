import { describe, expect, it } from 'vitest'
import type { AccessState, Grant } from './schemas/access'
import { administrationScope, initialsOf, roleName, rolesHere } from './accessRoles'

const grant = (role: string, engagement: string | null, space: string | null = null): Grant => ({
  subject_kind: 'account', subject_id: 'acc_1', role, engagement, space, expires_at: null,
})

const state = (over: Partial<AccessState> & { direct?: Grant[], viaGroups?: Grant[], sysadmin?: boolean }): AccessState => ({
  mode: 'required', transport: 'http', authenticated: true, client_address: null, notices: [], mask: null, sso: null,
  engagements: ['ENG-A', 'ENG-B'], engagement: 'ENG-A',
  principal: {
    id: 'acc_1', login: 'ada@example.org', display_name: 'Ada Brandt', system_administrator: over.sysadmin ?? false,
    credential: 'session', password_change_required: false, profile: null,
  },
  grants: { direct: over.direct ?? [], through_groups: over.viaGroups ?? [] },
  password_rule: { minimum_length: 15, maximum_length: 1024, conditions: [] },
  ...over,
})

describe('the roles a caller holds here', () => {
  it('lists the roles on this engagement, its spaces and the deployment, and none of another engagement', () => {
    const roles = rolesHere(state({
      direct: [grant('reader', 'ENG-A'), grant('writer', 'ENG-A', 'storefront'), grant('admin', 'ENG-B')],
      viaGroups: [grant('reader', null)],
    }))

    expect(roles.map((held) => [held.role, held.place])).toEqual([
      ['Reader', null], ['Writer', 'storefront'], ['Reader', 'in every engagement'],
    ])
  })

  it('names a role held twice once, and a system administrator first', () => {
    const roles = rolesHere(state({ sysadmin: true, direct: [grant('reader', 'ENG-A')], viaGroups: [grant('reader', 'ENG-A')] }))

    expect(roles.map((held) => held.role)).toEqual(['System administrator', 'Reader'])
  })
})

describe('what a caller administers', () => {
  it('is the deployment for a system administrator', () => {
    expect(administrationScope(state({ sysadmin: true }))).toEqual({ kind: 'deployment' })
  })

  it('is the engagement for an admin of it, directly or through a group', () => {
    expect(administrationScope(state({ direct: [grant('admin', 'ENG-A')] })))
      .toEqual({ kind: 'engagement', engagement: 'ENG-A' })
    expect(administrationScope(state({ viaGroups: [grant('admin', null)] })))
      .toEqual({ kind: 'engagement', engagement: 'ENG-A' })
  })

  it('is nothing for a reader, a writer, an admin of one space only or of another engagement', () => {
    expect(administrationScope(state({ direct: [grant('reader', 'ENG-A'), grant('writer', 'ENG-A')] }))).toBeNull()
    expect(administrationScope(state({ direct: [grant('admin', 'ENG-A', 'storefront')] }))).toBeNull()
    expect(administrationScope(state({ direct: [grant('admin', 'ENG-B')] }))).toBeNull()
    expect(administrationScope(null)).toBeNull()
    expect(administrationScope({ ...state({ sysadmin: true }), mode: 'none' })).toBeNull()
  })
})

describe('a role name', () => {
  it.each([['writer', 'Writer'], ['system-administrator', 'System administrator'], ['data_steward', 'Data steward']])(
    'of %s reads %s', (role, name) => { expect(roleName(role)).toBe(name) },
  )
})

describe('initials', () => {
  it.each([['Ada Brandt', 'AB'], ['admin', 'A'], ['mei.chen@partner.example', 'MC'], ['', '?']])('of %s are %s', (name, initials) => {
    expect(initialsOf(name)).toBe(initials)
  })
})
