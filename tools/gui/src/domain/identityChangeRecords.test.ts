import { describe, expect, it } from 'vitest'
import { changeSentence, inverseLabel, inverseOf } from './identityChangeRecords'

const record = (kind: string, subject: Record<string, string>, over: Record<string, unknown> = {}) => ({
  id: 'chg_1', at: 0, kind, by: 'usr_ada', subject, engagement: 'ENG', space: null, expires_at: null, ...over,
})
const NAMES: Record<string, string> = { usr_ada: 'Ada', usr_tom: 'Tom', grp_arch: 'Architects' }
const nameOf = (id: string) => NAMES[id] ?? id

describe('a recorded change', () => {
  it('reads as a sentence naming who did what to whom', () => {
    expect(changeSentence(record('assignment-added', {
      subject_kind: 'account', subject_id: 'usr_tom', role: 'writer', resource: 'Engagement::"ENG"',
    }, { space: 'storefront' }), nameOf)).toBe('Ada gave Tom Writer on the space storefront in ENG.')
    expect(changeSentence(record('membership-removed', { group: 'grp_arch', account: 'usr_tom' }), nameOf))
      .toBe('Ada removed Tom from Architects.')
    expect(changeSentence(record('account-disabled', { account: 'usr_tom' }, { by: 'os:root' }), nameOf))
      .toBe('root on the server disabled Tom.')
  })

  it('is taken back by its inverse, made from the engagement it was made in', () => {
    const removal = record('assignment-added', { subject_kind: 'group', subject_id: 'grp_arch', role: 'reader' })

    expect(inverseOf(removal, 'ENG')).toEqual({
      kind: 'remove_role', on: 'engagement', space: null, role: 'reader', subject_kind: 'group', subject_id: 'grp_arch',
    })
    expect(inverseOf(removal, 'OTHER')).toBeNull()
    expect(inverseOf(record('assignment-removed', { subject_kind: 'account', subject_id: 'usr_tom', role: 'admin' },
      { engagement: null, expires_at: 99 }), 'ENG')).toEqual({
      kind: 'assign_role', on: 'deployment', space: null, role: 'admin', subject_kind: 'account', subject_id: 'usr_tom',
      expires_at: 99,
    })
  })

  it('offers Enable for a disable, and nothing for a change that cannot be taken back', () => {
    const disabled = record('account-disabled', { account: 'usr_tom' })
    expect(inverseOf(disabled, 'ENG')).toEqual({ kind: 'enable_account', account_id: 'usr_tom' })
    expect(inverseLabel(disabled)).toBe('Enable')
    expect(inverseOf(record('token-revoked', { token: 'tok_1' }), 'ENG')).toBeNull()
    expect(inverseOf(record('password-link-issued', { account: 'usr_tom' }), 'ENG')).toBeNull()
  })
})
