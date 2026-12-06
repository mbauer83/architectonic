/**
 * Where each kind of notice is resolved, as one link beside the notice: activating the policies again,
 * reading the log entry, the roles a system administrator gave themselves, the account wrong passwords
 * were tried on, or — for the holder of that account — changing their own password.
 *
 * A kind with no page of its own is shown without a link.
 */
import { ACCOUNT_ADDRESSES, ADMINISTRATION_ADDRESSES } from '../router/accountAddresses'

export interface NoticeResolution {
  readonly label: string
  readonly to: string
}

const RESOLVED_AT: Readonly<Record<string, NoticeResolution>> = {
  'policy-set': { label: 'Policies', to: ADMINISTRATION_ADDRESSES.policies },
  'administrator-recovered': { label: 'Decision log', to: ADMINISTRATION_ADDRESSES.log },
  restored: { label: 'Decision log', to: ADMINISTRATION_ADDRESSES.log },
  'self-clearance': { label: 'Roles', to: ADMINISTRATION_ADDRESSES.roles },
  'wrong-passwords': { label: 'Accounts', to: ADMINISTRATION_ADDRESSES.accounts },
  'wrong-passwords-on-own-account': { label: 'Change password', to: ACCOUNT_ADDRESSES.password },
}

export const resolutionOf = (kind: string): NoticeResolution | null => RESOLVED_AT[kind] ?? null
