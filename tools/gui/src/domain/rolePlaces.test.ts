import { describe, expect, it } from 'vitest'
import type { AccessState } from './schemas/access'
import { assignmentOf, removalOf, rolePlaces } from './rolePlaces'

const state = (systemAdministrator: boolean, roles: string[]): AccessState => ({
  mode: 'required', transport: 'http', authenticated: true, client_address: null, notices: [], sso: null,
  engagements: ['ENG'], engagement: 'ENG', password_rule: { minimum_length: 15, maximum_length: 1024, conditions: [] },
  principal: {
    id: 'usr_1', login: 'ada', display_name: null, system_administrator: systemAdministrator, credential: 'session',
    password_change_required: false, profile: null,
  },
  grants: { direct: roles.map((role) => ({ subject_kind: 'account' as const, subject_id: 'usr_1', role, engagement: 'ENG', space: null, expires_at: null })), through_groups: [] },
  mask: {
    version: '1',
    cells: [
      { repository: 'ENG', space: null, kind: 'entity', type: '', read: true, write: true },
      { repository: 'ENG', space: 'storefront', kind: 'entity', type: '', read: true, write: true },
      { repository: 'enterprise', space: null, kind: 'entity', type: '', read: true, write: false },
    ],
  },
})

describe('the places a role is given on', () => {
  it('are the engagement and its spaces for an engagement admin, and never the deployment (5.6)', () => {
    expect(rolePlaces(state(false, ['admin'])).map((place) => place.label)).toEqual(['All of ENG', 'storefront in ENG'])
  })

  it('add every engagement for a system administrator', () => {
    expect(rolePlaces(state(true, [])).map((place) => place.key)).toEqual(['engagement', 'space:storefront', 'deployment'])
  })

  it('are none for someone who administers nothing', () => {
    expect(rolePlaces(state(false, ['writer']))).toEqual([])
  })

  it('make a row into the batch change that gives it, and a role into the one that takes it', () => {
    const places = rolePlaces(state(true, []))
    expect(assignmentOf({ kind: 'group', id: 'grp' }, { role: 'writer', place: 'space:storefront', until: '' }, places))
      .toEqual({ kind: 'assign_role', on: 'engagement', space: 'storefront', role: 'writer', subject_kind: 'group', subject_id: 'grp', expires_at: null })
    expect(removalOf({ subject_kind: 'account', subject_id: 'a', role: 'reader', engagement: 'OTHER', space: null, expires_at: null }, 'ENG'))
      .toBeNull()
  })
})
