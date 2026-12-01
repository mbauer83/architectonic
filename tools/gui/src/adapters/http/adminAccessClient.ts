import {
  AssuranceTransportSchema,
  PasswordLinkValiditySchema,
  AnyClientGrantSchema,
  AccountChangedSchema, AccountGrantsSchema, AccountSchema, AssignmentSchema, ChangesMadeSchema,
  DeploymentAccessSchema, GroupSchema, IdentityChangePreviewSchema, IdentityChangeRecordSchema, OwnedTokenSchema,
  PasswordLinkIssuedSchema, RoleSchema,
} from '../../domain/schemas/accessAdministration'
import type {
  AssuranceTransport,
  PasswordLinkValidity,
  AnyClientGrant,
  Account, AccountGrants, Assignment, ChangesMade, DeploymentAccess, Group, IdentityChangePreview,
  IdentityChangeRecord, OwnedToken, PasswordLinkIssued, Role,
} from '../../domain/schemas/accessAdministration'
import { AccountNameSchema, type AccountName } from '../../domain/schemas/access'
import type { components } from '../../domain/schemas/openapi.generated'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import { decoded, everyItem, request } from './accessClient'
import { buildUrl } from './httpTransport'

/**
 * The administration API over HTTP (`/admin/api/access/…`): accounts, groups, roles, the batch of
 * identity changes, their history, the deployment's settings and every token.
 *
 * A change that can widen or narrow access is asked `preview` first: the server answers what it would
 * change, for whom, and makes nothing. A refusal is thrown as `AccessRefused`, as on the access surface.
 */

type Query = Parameters<typeof buildUrl>[1]
const admin = (path: string, query?: Query): string => buildUrl(`/access${path}`, query, true)
const segment = encodeIdentitySegment

/** One change of the batch, exactly as the server reads it. */
export type IdentityChange = components['schemas']['IdentityChanges']['changes'][number]
export type AccountChange = components['schemas']['AccountChange']
export type NewAccount = components['schemas']['NewAccount']

export interface AccountFilter {
  readonly q?: string
  readonly state?: 'active' | 'disabled' | 'purged'
  readonly sign_in?: 'local' | 'provider'
  readonly ending_within_days?: number
}

export const listAccounts = (filter: AccountFilter = {}): Promise<readonly Account[]> =>
  everyItem(admin('/accounts', { ...filter, sort: 'login' }), AccountSchema)

export const createAccount = async (account: NewAccount): Promise<Account> =>
  decoded(await request(admin('/accounts'), 'POST', account), AccountSchema)

/** Change an account; with `preview`, only say what it would change for whom. */
export const updateAccount = async (
  id: string, change: AccountChange, preview = false,
): Promise<IdentityChangePreview | null> =>
  (await decoded(
    await request(admin(`/accounts/${segment(id)}`, { preview }), 'PATCH', change), AccountChangedSchema,
  )).would_change

export const readAccountGrants = async (id: string): Promise<AccountGrants> =>
  decoded(await request(admin(`/accounts/${segment(id)}/grants`), 'GET'), AccountGrantsSchema)

/** A link to set the account's password; with `signOut`, its sessions and tokens end now. */
export const issuePasswordLink = async (id: string, signOut: boolean): Promise<PasswordLinkIssued> =>
  decoded(
    await request(admin(`/accounts/${segment(id)}/password-links`), 'POST', { sign_out: signOut }),
    PasswordLinkIssuedSchema,
  )

/** Accounts by part of a name or address, as any administrator may look them up. */
export const listAccountNames = (q?: string): Promise<readonly AccountName[]> =>
  everyItem(admin('/account-names', { q }), AccountNameSchema)

/** Make every change of `changes` in one transaction, or — with `preview` — say what they would change. */
export const makeChanges = async (changes: readonly IdentityChange[], preview = false): Promise<ChangesMade> =>
  decoded(await request(admin('/changes', { preview }), 'POST', { changes }), ChangesMadeSchema)

export interface ChangeFilter {
  readonly kind?: string
  readonly subject?: string
  readonly from?: number
  readonly to?: number
}

export const listChanges = (filter: ChangeFilter = {}): Promise<readonly IdentityChangeRecord[]> =>
  everyItem(admin('/changes', { ...filter }), IdentityChangeRecordSchema)

export const listGroups = (q?: string): Promise<readonly Group[]> => everyItem(admin('/groups', { q }), GroupSchema)

export const createGroup = async (name: string, scope: Group['scope']): Promise<Group> =>
  decoded(await request(admin('/groups'), 'POST', { name, scope }), GroupSchema)

export const renameGroup = async (id: string, name: string): Promise<Group> =>
  decoded(await request(admin(`/groups/${segment(id)}`), 'PATCH', { name }), GroupSchema)

const previewOrNothing = async (response: Response): Promise<IdentityChangePreview | null> =>
  response.status === 204 ? null : decoded(response, IdentityChangePreviewSchema)

export const deleteGroup = async (id: string, preview = false): Promise<IdentityChangePreview | null> =>
  previewOrNothing(await request(admin(`/groups/${segment(id)}`, { preview }), 'DELETE'))

export const listRoles = (): Promise<readonly Role[]> => everyItem(admin('/roles'), RoleSchema)

export interface AssignmentFilter {
  readonly space?: string
  readonly subject?: string
}

export const listAssignments = (filter: AssignmentFilter = {}): Promise<readonly Assignment[]> =>
  everyItem(admin('/assignments', { ...filter }), AssignmentSchema)

export const readDeployment = async (): Promise<DeploymentAccess> =>
  decoded(await request(admin('/deployment'), 'GET'), DeploymentAccessSchema)

export const listAllTokens = (): Promise<readonly OwnedToken[]> => everyItem(admin('/tokens'), OwnedTokenSchema)

export const revokeAnyToken = async (id: string): Promise<void> => {
  await request(admin(`/tokens/${segment(id)}`), 'DELETE')
}

/** Every app any account allowed, with whose allowing it is. */
export const listAllClientGrants = (): Promise<readonly AnyClientGrant[]> =>
  everyItem(admin('/oauth/grants'), AnyClientGrantSchema)

/** Disconnect an app for one account: what that account allowed it ends now. */
export const endAnyClientGrant = async (id: string): Promise<void> => {
  await request(admin(`/oauth/grants/${segment(id)}`), 'DELETE')
}

export const readLinkValidity = async (): Promise<PasswordLinkValidity> =>
  decoded(await request(admin('/password-link-validity'), 'GET'), PasswordLinkValiditySchema)

/** State both validities; null goes back to the deployment's setting. Refused whole outside a range. */
export const replaceLinkValidity = async (
  change: { readonly reset_minutes: number | null, readonly invitation_hours: number | null },
): Promise<PasswordLinkValidity> =>
  decoded(await request(admin('/password-link-validity'), 'PUT', change), PasswordLinkValiditySchema)

export const readAssuranceTransport = async (): Promise<AssuranceTransport> =>
  decoded(await request(admin('/assurance-transport'), 'GET'), AssuranceTransportSchema)

/** State the most sensitive level served over plain HTTP; null goes back to the default, TLP:GREEN. */
export const replaceAssuranceTransport = async (level: string | null): Promise<AssuranceTransport> =>
  decoded(await request(admin('/assurance-transport'), 'PUT', { level }), AssuranceTransportSchema)

export type { Account, AccountGrants, Group, IdentityChangePreview, IdentityChangeRecord, Role }
