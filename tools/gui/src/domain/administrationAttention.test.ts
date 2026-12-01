import { describe, expect, it } from 'vitest'
import { needsAttention } from './administrationAttention'

const NOW = 1_800_000_000
const DAY = 86_400

const account = (id: string, expires_at: number | null, state: 'active' | 'disabled' = 'active') => ({
  id, login: `${id}@example.org`, display_name: id.toUpperCase(), email: null, origin: 'local' as const, provider: null,
  address_conflict: null,
  state, system_administrator: false, created_at: 0, disabled_at: null, expires_at,
})

describe('what needs attention', () => {
  it('is nothing when nothing ends, nothing is held back and no token moved', () => {
    expect(needsAttention({ now: NOW, accounts: [account('a', null)], groups: [], tokens: [] })).toEqual([])
  })

  it('says each thing once, in one line, with where it is resolved', () => {
    const items = needsAttention({
      now: NOW,
      policySet: {
        activation_id: 'act', activated_at: null, activated_by: null, engine_version: '4', policies: '', roles: [],
        awaiting_reactivation: [
          { repository: 'ENG', space: null, kind: 'entity', type: '', action: 'read' },
          { repository: 'ENG', space: null, kind: 'diagram', type: '', action: 'read' },
          { repository: 'ENG', space: 'storefront', kind: 'entity', type: '', action: 'write' },
        ],
      },
      accounts: [account('mei', NOW + 3 * DAY), account('far', NOW + 30 * DAY), account('off', NOW + DAY, 'disabled')],
      groups: [{
        id: 'grp', name: 'Architects', scope: 'engagement', engagement: 'ENG', holds_roles_on: [], deactivated: null,
        members: [{ account_id: 'mei', expires_at: NOW + 2 * DAY }, { account_id: 'far', expires_at: null }],
      }],
      names: [{ id: 'mei', login: 'mei@example.org', display_name: 'Mei Chen' }],
    })

    expect(items.map((item) => [item.target, item.text])).toEqual([
      ['policies', '2 places closed since the upgrade. Activate again to open them.'],
      ['accounts', expect.stringMatching(/^MEI's account ends /)],
      ['groups', expect.stringMatching(/^Mei Chen leaves Architects /)],
    ])
  })
})
