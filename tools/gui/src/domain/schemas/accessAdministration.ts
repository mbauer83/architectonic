import { Schema } from 'effect'
import { GrantSchema, TokenAddressSchema, TokenScopeSchema } from './access'

/**
 * The administration surface: accounts, groups, roles, the batch of identity changes and its preview,
 * the history of those changes, the deployment's settings and every token.
 *
 * Held against the generated OpenAPI types in `openapi.contract.accessAdministration.test-d.ts`.
 */

/** A page of a collection, as every list read answers. */
export const page = <A, I>(item: Schema.Schema<A, I>) => Schema.Struct({
  items: Schema.Array(item),
  next_cursor: Schema.NullOr(Schema.String),
  total: Schema.Number,
})

export const AccountSchema = Schema.Struct({
  id: Schema.String,
  login: Schema.NullOr(Schema.String),
  display_name: Schema.NullOr(Schema.String),
  email: Schema.NullOr(Schema.String),
  origin: Schema.Literal('local', 'provider'),
  provider: Schema.NullOr(Schema.String),
  /** The provider's address for the account is another account's: it keeps `kept`, and mail is held. */
  address_conflict: Schema.NullOr(Schema.Struct({
    kept: Schema.NullOr(Schema.String),
    provider: Schema.String,
    since: Schema.Number,
  })),
  state: Schema.Literal('active', 'disabled', 'purged'),
  system_administrator: Schema.Boolean,
  created_at: Schema.Number,
  disabled_at: Schema.NullOr(Schema.Number),
  expires_at: Schema.NullOr(Schema.Number),
})
export type Account = typeof AccountSchema.Type
export const AccountListSchema = page(AccountSchema)

/** Which cells a change opens or closes, for whom; `digest` names the state previewed. */
export const MaskChangeSchema = Schema.Struct({
  subject: Schema.String,
  repository: Schema.String,
  space: Schema.NullOr(Schema.String),
  kind: Schema.String,
  type: Schema.String,
  action: Schema.Literal('read', 'write'),
})
export type MaskChange = typeof MaskChangeSchema.Type

export const IdentityChangePreviewSchema = Schema.Struct({
  digest: Schema.String,
  gained: Schema.Array(MaskChangeSchema),
  gained_total: Schema.Number,
  lost: Schema.Array(MaskChangeSchema),
  lost_total: Schema.Number,
})
export type IdentityChangePreview = typeof IdentityChangePreviewSchema.Type

export const AccountChangedSchema = Schema.Struct({
  ...AccountSchema.fields,
  would_change: Schema.NullOr(IdentityChangePreviewSchema),
})

/** A batch made or previewed: how many changes, the batch's id, and the id each new account was given by its ref. */
export const ChangesMadeSchema = Schema.Struct({
  made: Schema.Number,
  batch: Schema.NullOr(Schema.String),
  created: Schema.Record({ key: Schema.String, value: Schema.String }),
  would_change: Schema.NullOr(IdentityChangePreviewSchema),
})
export type ChangesMade = typeof ChangesMadeSchema.Type

export const HeldTokenSchema = Schema.Struct({
  id: Schema.String,
  name: Schema.String,
  expires_at: Schema.Number,
  scope: TokenScopeSchema,
})

/** Everything an account reaches anything through. */
export const AccountGrantsSchema = Schema.Struct({
  system_administrator: Schema.Boolean,
  direct: Schema.Array(GrantSchema),
  through_groups: Schema.Array(GrantSchema),
  groups: Schema.Array(Schema.String),
  tokens: Schema.Array(HeldTokenSchema),
})
export type AccountGrants = typeof AccountGrantsSchema.Type

export const PasswordLinkIssuedSchema = Schema.Struct({
  kind: Schema.Literal('invite', 'reset'),
  delivery: Schema.Literal('sent', 'not_sent', 'shown'),
  link: Schema.NullOr(Schema.String),
  expires_at: Schema.Number,
  reason: Schema.NullOr(Schema.String),
})
export type PasswordLinkIssued = typeof PasswordLinkIssuedSchema.Type

/** Deactivated because the engagement it is scoped to was detached, and since when. */
export const DeactivatedSchema = Schema.Struct({ engagement: Schema.String, since: Schema.Number })
export type Deactivated = typeof DeactivatedSchema.Type

export const GroupMemberSchema = Schema.Struct({ account_id: Schema.String, expires_at: Schema.NullOr(Schema.Number) })
export type GroupMember = typeof GroupMemberSchema.Type

/** A group, and the one place it belongs to: the deployment, or one engagement. */
export const GroupSchema = Schema.Struct({
  id: Schema.String,
  name: Schema.String,
  scope: Schema.Literal('deployment', 'engagement'),
  engagement: Schema.NullOr(Schema.String),
  members: Schema.Array(GroupMemberSchema),
  holds_roles_on: Schema.Array(Schema.String),
  deactivated: Schema.NullOr(DeactivatedSchema),
})
export type Group = typeof GroupSchema.Type
export const GroupPageSchema = page(GroupSchema)

export const RoleSchema = Schema.Struct({ id: Schema.String, name: Schema.String, shipped: Schema.Boolean })
export type Role = typeof RoleSchema.Type
export const RolePageSchema = page(RoleSchema)

export const AssignmentSchema = Schema.Struct({
  id: Schema.String,
  subject_kind: Schema.Literal('account', 'group'),
  subject_id: Schema.String,
  role: Schema.String,
  engagement: Schema.NullOr(Schema.String),
  space: Schema.NullOr(Schema.String),
  expires_at: Schema.NullOr(Schema.Number),
  deactivated: Schema.NullOr(DeactivatedSchema),
})
export type Assignment = typeof AssignmentSchema.Type
export const AssignmentPageSchema = page(AssignmentSchema)

/** One administrative change as it was recorded: what, about whom, by whom, when. */
export const IdentityChangeRecordSchema = Schema.Struct({
  id: Schema.String,
  at: Schema.Number,
  kind: Schema.String,
  by: Schema.NullOr(Schema.String),
  subject: Schema.Record({ key: Schema.String, value: Schema.String }),
  /** The batch it was made in; changes of one batch share it. */
  batch: Schema.NullOr(Schema.String),
  engagement: Schema.NullOr(Schema.String),
  space: Schema.NullOr(Schema.String),
  expires_at: Schema.NullOr(Schema.Number),
})
export type IdentityChangeRecord = typeof IdentityChangeRecordSchema.Type
export const IdentityChangeRecordPageSchema = page(IdentityChangeRecordSchema)

export const DeploymentAccessSchema = Schema.Struct({
  mode: Schema.Literal('none', 'required'),
  transport: Schema.Literal('http', 'https'),
  public_origin: Schema.NullOr(Schema.String),
  client_address_header: Schema.String,
  client_networks: Schema.Array(Schema.String),
  trusted_proxies: Schema.Array(Schema.String),
  session_idle_seconds: Schema.Number,
  session_absolute_seconds: Schema.Number,
  login_failure_limit: Schema.Number,
  login_lock_seconds: Schema.Number,
  password_login: Schema.Literal('everyone', 'break_glass'),
  token_default_days: Schema.Number,
  token_max_days: Schema.Number,
  mail_configured: Schema.Boolean,
  /** Whether an administrator may give a new local account its first password (`auth.initial_password`). */
  initial_password_allowed: Schema.Boolean,
  mcp_oauth: Schema.Boolean,
  sso: Schema.NullOr(Schema.Struct({ issuer: Schema.String, label: Schema.String, leeway_seconds: Schema.Number })),
})
export type DeploymentAccess = typeof DeploymentAccessSchema.Type

/** Any account's token, as the deployment's list shows it. */
export const OwnedTokenSchema = Schema.Struct({
  id: Schema.String,
  owner_id: Schema.String,
  owner_login: Schema.NullOr(Schema.String),
  name: Schema.String,
  scope: TokenScopeSchema,
  created_at: Schema.Number,
  expires_at: Schema.Number,
  revoked_at: Schema.NullOr(Schema.Number),
  last_used_at: Schema.NullOr(Schema.Number),
  last_address: Schema.NullOr(Schema.String),
  used_from_a_new_address: Schema.Boolean,
  addresses: Schema.Array(TokenAddressSchema),
})
export type OwnedToken = typeof OwnedTokenSchema.Type
export const AllTokensSchema = page(OwnedTokenSchema)

/** A cell a policy set holds back until it is activated again. */
export const HeldBackCellSchema = Schema.Struct({
  repository: Schema.String,
  space: Schema.NullOr(Schema.String),
  kind: Schema.String,
  type: Schema.String,
  action: Schema.Literal('read', 'write'),
})

export const PolicySetSchema = Schema.Struct({
  activation_id: Schema.String,
  activated_at: Schema.NullOr(Schema.Number),
  activated_by: Schema.NullOr(Schema.String),
  engine_version: Schema.String,
  policies: Schema.String,
  roles: Schema.Array(Schema.String),
  awaiting_reactivation: Schema.Array(HeldBackCellSchema),
})
export type PolicySet = typeof PolicySetSchema.Type


/** What a policy text would change against the one in force, and every reason it could not be activated. */
export const PolicyPreviewSchema = Schema.Struct({
  ...IdentityChangePreviewSchema.fields,
  problems: Schema.Array(Schema.String),
})
export type PolicyPreview = typeof PolicyPreviewSchema.Type

export const PolicyActivationSchema = Schema.Struct({
  id: Schema.String,
  at: Schema.Number,
  by: Schema.String,
  engine_version: Schema.String,
  policy_digest: Schema.String,
  held_back: Schema.Number,
  in_force: Schema.Boolean,
})
export type PolicyActivation = typeof PolicyActivationSchema.Type
export const PolicyActivationPageSchema = page(PolicyActivationSchema)

export const PolicyActivationTextSchema = Schema.Struct({ ...PolicyActivationSchema.fields, policies: Schema.String })
export type PolicyActivationText = typeof PolicyActivationTextSchema.Type

/** One decision of the log: who was allowed or refused which operation on what, and what decided it. */
export const DecisionSchema = Schema.Struct({
  entry_id: Schema.String,
  at: Schema.Number,
  principal_id: Schema.String,
  principal_login: Schema.NullOr(Schema.String),
  token_id: Schema.NullOr(Schema.String),
  token_name: Schema.NullOr(Schema.String),
  operation_id: Schema.String,
  action: Schema.String,
  resource: Schema.String,
  outcome: Schema.Literal('allow', 'deny'),
  reason: Schema.NullOr(Schema.String),
  determining: Schema.Array(Schema.String),
})
export type Decision = typeof DecisionSchema.Type
export const DecisionPageSchema = page(DecisionSchema)

/** How often one account read one place on one day. */
export const ReadCountSchema = Schema.Struct({
  day: Schema.Number,
  principal_id: Schema.String,
  resource: Schema.String,
  count: Schema.Number,
})
export type ReadCount = typeof ReadCountSchema.Type
export const ReadCountPageSchema = page(ReadCountSchema)

/** An app some account allowed, as the deployment's list shows it. */
export const AnyClientGrantSchema = Schema.Struct({
  id: Schema.String,
  account_id: Schema.String,
  account_login: Schema.NullOr(Schema.String),
  client_id: Schema.String,
  client_name: Schema.String,
  resource: Schema.String,
  scopes: Schema.Array(Schema.String),
  approved_at: Schema.Number,
  usable_until: Schema.Number,
})
export type AnyClientGrant = typeof AnyClientGrantSchema.Type
export const AnyClientGrantListSchema = page(AnyClientGrantSchema)

/** How long one kind of password link stays usable, the range it is held to, and who stated it. */
export const LinkValiditySchema = Schema.Struct({
  value: Schema.Number,
  unit: Schema.Literal('minutes', 'hours'),
  minimum: Schema.Number,
  maximum: Schema.Number,
  setting: Schema.Number,
  changed_at: Schema.NullOr(Schema.Number),
  changed_by: Schema.NullOr(Schema.String),
})
export type LinkValidity = typeof LinkValiditySchema.Type

export const PasswordLinkValiditySchema = Schema.Struct({ reset: LinkValiditySchema, invitation: LinkValiditySchema })
export type PasswordLinkValidity = typeof PasswordLinkValiditySchema.Type

/** The most sensitive level the assurance store serves over plain HTTP, the default, and who stated it. */
export const AssuranceTransportSchema = Schema.Struct({
  /** Whether accounts are served over plain HTTP now, so the level holds. */
  applies: Schema.Boolean,
  level: Schema.String,
  default: Schema.String,
  changed_at: Schema.NullOr(Schema.Number),
  changed_by: Schema.NullOr(Schema.String),
})
export type AssuranceTransport = typeof AssuranceTransportSchema.Type
