import type { Account, Group, OwnedToken, PolicySet } from './schemas/accessAdministration'
import type { AccountName } from './schemas/access'
import { endsWithin, shownDay } from './posixTime'

/**
 * What needs an administrator's attention, composed from the lists they may read — there is no route of
 * its own: places held back since an upgrade, a token used from a new address, accounts and memberships
 * that end within the window. One line and one link each.
 */

/** How far ahead an ending is worth saying (acceptance AH.2, Q21: fixed in 0.13.0). */
export const ATTENTION_DAYS = 14

/** Where an item is resolved: a section of the administration area. */
export type AttentionTarget = 'policies' | 'tokens' | 'accounts' | 'groups'

export interface AttentionItem {
  readonly key: string
  readonly text: string
  readonly target: AttentionTarget
  readonly linkLabel: string
}

/** What was readable to this administrator; a list they may not read is absent, not empty. */
export interface AttentionSources {
  readonly now: number
  readonly policySet?: PolicySet
  readonly tokens?: readonly OwnedToken[]
  readonly accounts?: readonly Account[]
  readonly groups?: readonly Group[]
  readonly names?: readonly AccountName[]
}

const nameIn = (names: readonly AccountName[] | undefined, id: string): string => {
  const found = names?.find((name) => name.id === id)
  return found?.display_name ?? found?.login ?? 'An account'
}

const heldBack = (policySet: PolicySet | undefined): AttentionItem[] => {
  const places = new Set((policySet?.awaiting_reactivation ?? [])
    .map((cell) => `${cell.repository}|${cell.space ?? ''}`))
  return places.size === 0 ? [] : [{
    key: 'held-back', target: 'policies', linkLabel: 'Policies',
    text: `${places.size} ${places.size === 1 ? 'place' : 'places'} closed since the upgrade.`
      + ' Activate again to open them.',
  }]
}

const newAddresses = (tokens: readonly OwnedToken[] | undefined, now: number): AttentionItem[] =>
  (tokens ?? [])
    .filter((token) => token.used_from_a_new_address && token.revoked_at === null && token.expires_at > now)
    .map((token) => ({
      key: `token-${token.id}`, target: 'tokens', linkLabel: 'Token',
      text: `${token.owner_login ?? 'A removed account'}'s token ${token.name} was used from a new address.`,
    }))

const endingAccounts = (accounts: readonly Account[] | undefined, now: number): AttentionItem[] =>
  (accounts ?? [])
    .filter((account) => account.state === 'active' && endsWithin(account.expires_at, now, ATTENTION_DAYS))
    .map((account) => ({
      key: `account-${account.id}`, target: 'accounts', linkLabel: 'Accounts',
      text: `${account.display_name ?? account.login ?? account.id}'s account ends ${shownDay(account.expires_at)}.`,
    }))

const endingMemberships = (sources: AttentionSources): AttentionItem[] =>
  (sources.groups ?? []).flatMap((group) => group.members
    .filter((member) => endsWithin(member.expires_at, sources.now, ATTENTION_DAYS))
    .map((member) => ({
      key: `member-${group.id}-${member.account_id}`, target: 'groups' as const, linkLabel: 'Groups',
      text: `${nameIn(sources.names, member.account_id)} leaves ${group.name} ${shownDay(member.expires_at)}.`,
    })))

export const needsAttention = (sources: AttentionSources): readonly AttentionItem[] => [
  ...heldBack(sources.policySet),
  ...newAddresses(sources.tokens, sources.now),
  ...endingAccounts(sources.accounts, sources.now),
  ...endingMemberships(sources),
]
