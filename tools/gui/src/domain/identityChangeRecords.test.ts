import { describe, expect, it } from 'vitest'
import { batchSentence, changeRows, changeSentence, inverseLabel, inverseOf, inversesOf } from './identityChangeRecords'

const record = (kind: string, subject: Record<string, string>, over: Record<string, unknown> = {}) => ({
  id: 'chg_1', at: 0, kind, by: 'usr_ada', subject, engagement: 'ENG', space: null, expires_at: null, batch: null,
  ...over,
})
const NAMES: Record<string, string> = { usr_ada: 'Ada', usr_tom: 'Tom', grp_arch: 'Architects' }
const nameOf = (id: string) => NAMES[id] ?? id

describe('a recorded change', () => {
  it('reads as a sentence naming who did what to whom', () => {
    expect(changeSentence(record('assignment-added', {
      subject_kind: 'account', subject_id: 'usr_tom', role: 'writer', resource: 'Engagement::"ENG"',
    }, { space: 'storefront' }), nameOf)).toBe('Ada gave Tom Writer on the space storefront in ENG.')
    expect(changeSentence(record('assignment-added', {
      subject_kind: 'account', subject_id: 'usr_tom', role: 'reader',
    }, { engagement: null }), nameOf)).toBe('Ada gave Tom Reader in every engagement.')
    expect(changeSentence(record('assignment-removed', {
      subject_kind: 'account', subject_id: 'usr_tom', role: 'reader',
    }, { engagement: null, space: 'storefront' }), nameOf))
      .toBe('Ada took Reader on the space storefront in every engagement from Tom.')
    expect(changeSentence(record('assignment-added', {
      subject_kind: 'account', subject_id: 'usr_tom', role: 'reader',
    }), nameOf)).toBe('Ada gave Tom Reader on ENG.')
    expect(changeSentence(record('membership-removed', { group: 'grp_arch', account: 'usr_tom' }), nameOf))
      .toBe('Ada removed Tom from Architects.')
    expect(changeSentence(record('account-disabled', { account: 'usr_tom' }, { by: 'os:root' }), nameOf))
      .toBe('root on the server disabled Tom.')
  })

  it('names the identity provider as the author of its membership changes', () => {
    const membership = record('membership-added', { group: 'grp_arch', account: 'usr_tom' }, {
      by: 'identity-provider',
    })
    expect(changeSentence(membership, nameOf)).toBe('the identity provider added Tom to Architects.')
  })

  it('uses the author of a password link redemption and supports older records without an author', () => {
    expect(changeSentence(record('password-link-redeemed', {}, { by: 'usr_tom' }), nameOf))
      .toBe('Tom set a password by link.')
    expect(changeSentence(record('password-link-redeemed', { account: 'usr_tom' }, { by: null }), nameOf))
      .toBe('Tom set a password by link.')
    expect(changeSentence(record('token-revoked', {}, { by: null }), nameOf)).toBe('Someone revoked a token.')
  })

  it('describes the sign-ins that opened and cleared a provider address conflict', () => {
    const subject = { account: 'usr_tom' }
    const author = { by: 'usr_tom' }
    expect(changeSentence(record('address-conflict-opened', subject, author), nameOf))
      .toBe('Tom signed in with a conflicting provider address.')
    expect(changeSentence(record('address-conflict-cleared', subject, author), nameOf))
      .toBe('Tom signed in and the provider address conflict cleared.')
    expect(inverseOf(record('address-conflict-cleared', subject, author), 'ENG')).toBeNull()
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

describe('the history as rows', () => {
  it('puts the changes of one batch in one row, in the place of its newest, and a lone change in its own', () => {
    const rows = changeRows([
      record('assignment-added', { subject_kind: 'account', subject_id: 'usr_tom', role: 'reader' }, { id: 'c3', batch: 'b1' }),
      record('account-disabled', { account: 'usr_tom' }, { id: 'c2' }),
      record('membership-added', { group: 'grp_arch', account: 'usr_tom' }, { id: 'c1', batch: 'b1' }),
    ])

    expect(rows.map((row) => [row.key, row.records.map((each) => each.id)])).toEqual([['b1', ['c3', 'c1']], ['c2', ['c2']]])
    expect(rows[0] === undefined ? '' : batchSentence(rows[0], nameOf)).toBe('Ada made 2 changes at once.')
    expect(rows[0] === undefined ? [] : inversesOf(rows[0], 'ENG').map((change) => change.kind)).toEqual(['remove_member', 'remove_role'])
  })
})
