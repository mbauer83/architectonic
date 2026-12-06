import { describe, expect, it } from 'vitest'
import { ACCOUNT_ADDRESSES, ADMINISTRATION_ADDRESSES } from '../../router/accountAddresses'
import { resolutionOf } from '../noticeResolution'

/** Each notice is one line with one link to where it is resolved; the two about wrong passwords included. */
describe('where a notice is resolved', () => {
  it('sends a system administrator told of wrong passwords to the accounts', () => {
    expect(resolutionOf('wrong-passwords')).toEqual({ label: 'Accounts', to: ADMINISTRATION_ADDRESSES.accounts })
  })

  it('sends the holder of the account they were tried on to change their password', () => {
    expect(resolutionOf('wrong-passwords-on-own-account')).toEqual({
      label: 'Change password', to: ACCOUNT_ADDRESSES.password,
    })
  })

  it.each([
    ['policy-set', ADMINISTRATION_ADDRESSES.policies],
    ['administrator-recovered', ADMINISTRATION_ADDRESSES.log],
    ['restored', ADMINISTRATION_ADDRESSES.log],
    ['self-clearance', ADMINISTRATION_ADDRESSES.roles],
  ])('keeps the link of %s', (kind, to) => {
    expect(resolutionOf(kind)?.to).toBe(to)
  })

  it('shows a kind with no page of its own without a link', () => {
    expect(resolutionOf('something-else')).toBeNull()
  })
})
