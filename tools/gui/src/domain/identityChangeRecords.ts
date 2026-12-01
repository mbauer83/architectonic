import type { IdentityChangeRecord } from './schemas/accessAdministration'
import type { components } from './schemas/openapi.generated'
import { roleName } from './accessRoles'
import { shownDay } from './posixTime'

/**
 * A recorded administrative change as a sentence, and the change that takes it back.
 *
 * Reverting is not a route: the page posts the inverse to the batch route, previewed first, as a new
 * change of its own. Only changes whose inverse is a change the batch makes can be reverted; a password
 * link, a revoked token or a purged account cannot be taken back, and say so by having no inverse.
 */

type IdentityChange = components['schemas']['IdentityChanges']['changes'][number]

/** Names for ids: accounts and groups as the page could read them. */
export type NameOf = (id: string) => string

const place = (record: IdentityChangeRecord): string => {
  if (record.engagement === null) return 'the whole deployment'
  return record.space === null ? record.engagement : `the space ${record.space} in ${record.engagement}`
}
const until = (record: IdentityChangeRecord): string =>
  record.expires_at === null ? '' : ` until ${shownDay(record.expires_at)}`

const SENTENCES: Readonly<Record<string, (record: IdentityChangeRecord, name: NameOf, who: string) => string>> = {
  'assignment-added': (record, name, who) =>
    `${who} gave ${name(record.subject.subject_id ?? '')} ${roleName(record.subject.role ?? '')}`
    + ` on ${place(record)}${until(record)}.`,
  'assignment-removed': (record, name, who) =>
    `${who} took ${roleName(record.subject.role ?? '')} on ${place(record)}`
    + ` from ${name(record.subject.subject_id ?? '')}.`,
  'membership-added': (record, name, who) =>
    `${who} added ${name(record.subject.account ?? '')} to ${name(record.subject.group ?? '')}${until(record)}.`,
  'membership-removed': (record, name, who) =>
    `${who} removed ${name(record.subject.account ?? '')} from ${name(record.subject.group ?? '')}.`,
  'account-disabled': (record, name, who) => `${who} disabled ${name(record.subject.account ?? '')}.`,
  'account-enabled': (record, name, who) => `${who} enabled ${name(record.subject.account ?? '')}.`,
  'account-purged': (_record, _name, who) => `${who} removed an account for good.`,
  'address-conflict-opened': (_record, _name, who) => `${who} signed in with a conflicting provider address.`,
  'address-conflict-cleared': (_record, _name, who) => `${who} signed in and the provider address conflict cleared.`,
  'token-revoked': (_record, _name, who) => `${who} revoked a token.`,
  'password-link-issued': (record, name, who) =>
    `${who} issued a password link for ${name(record.subject.account ?? '')}.`,
  'password-link-redeemed': (_record, _name, who) => `${who} set a password by link.`,
  'administrator-recovered': (_record, _name, who) => `${who} created or reset a system administrator on the server.`,
}

/** Older password redemptions named the account in the subject only. */
const actor = (record: IdentityChangeRecord, name: NameOf): string => {
  const by = record.by ?? (record.kind === 'password-link-redeemed' ? record.subject.account : undefined)
  if (by === undefined) return 'Someone'
  if (by === 'identity-provider') return 'the identity provider'
  return by.startsWith('os:') ? `${by.slice(3)} on the server` : name(by)
}

export const changeSentence = (record: IdentityChangeRecord, name: NameOf): string => {
  const say = SENTENCES[record.kind]
  return say === undefined ? `${actor(record, name)}: ${record.kind}.` : say(record, name, actor(record, name))
}

const subjectKind = (value: string | undefined): 'account' | 'group' => (value === 'group' ? 'group' : 'account')

/** The role a recorded assignment names, as the batch names it; null for another engagement than `here`. */
const roleOf = (record: IdentityChangeRecord, here: string | null) => {
  if (record.engagement !== null && record.engagement !== here) return null
  return {
    on: record.engagement === null ? 'deployment' as const : 'engagement' as const,
    space: record.space, role: record.subject.role ?? '',
    subject_kind: subjectKind(record.subject.subject_kind), subject_id: record.subject.subject_id ?? '',
  }
}

/**
 * The change that takes `record` back, made from the engagement `here`; null where there is none, or
 * where the change was made in another engagement and is taken back from there.
 */
export const inverseOf = (record: IdentityChangeRecord, here: string | null): IdentityChange | null => {
  const account = record.subject.account ?? ''
  const group = record.subject.group ?? ''
  switch (record.kind) {
    case 'assignment-added': {
      const role = roleOf(record, here)
      return role === null ? null : { kind: 'remove_role', ...role }
    }
    case 'assignment-removed': {
      const role = roleOf(record, here)
      return role === null ? null : { kind: 'assign_role', ...role, expires_at: record.expires_at }
    }
    case 'membership-added': return { kind: 'remove_member', group_id: group, account_id: account }
    case 'membership-removed':
      return { kind: 'add_member', group_id: group, account_id: account, expires_at: record.expires_at }
    case 'account-disabled': return { kind: 'enable_account', account_id: account }
    case 'account-enabled': return { kind: 'disable_account', account_id: account }
    default: return null
  }
}

/** The label of the act that takes a change back: a disable offers *Enable*. */
export const inverseLabel = (record: IdentityChangeRecord): string =>
  record.kind === 'account-disabled' ? 'Enable' : 'Revert…'

/** One row of the change history: a change made alone, or every change one batch made. */
export interface ChangeRow {
  readonly key: string
  readonly records: readonly IdentityChangeRecord[]
}

/** The history as rows, newest first: the changes of one batch together, in the place of its newest. */
export const changeRows = (records: readonly IdentityChangeRecord[]): readonly ChangeRow[] => {
  const rows: { key: string, records: IdentityChangeRecord[] }[] = []
  const byBatch = new Map<string, { key: string, records: IdentityChangeRecord[] }>()
  for (const record of records) {
    const batch = record.batch
    const row = batch === null ? undefined : byBatch.get(batch)
    if (row !== undefined) {
      row.records.push(record)
      continue
    }
    const made = { key: batch ?? record.id, records: [record] }
    if (batch !== null) byBatch.set(batch, made)
    rows.push(made)
  }
  return rows
}

/** A batch in one sentence: who made how many changes at once. */
export const batchSentence = (row: ChangeRow, name: NameOf): string => {
  const [first] = row.records
  if (first === undefined) return ''
  return `${actor(first, name)} made ${row.records.length} changes at once.`
}

/** What takes a whole row back: the inverse of each of its changes that has one, newest last. */
export const inversesOf = (row: ChangeRow, here: string | null): IdentityChange[] =>
  [...row.records].reverse()
    .map((record) => inverseOf(record, here))
    .filter((change): change is IdentityChange => change !== null)
