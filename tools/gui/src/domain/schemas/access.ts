import { Schema } from 'effect'

/**
 * The access surface: who the caller is, how the deployment is reached, and the caller's own tokens.
 *
 * Held against the generated OpenAPI types in `openapi.contract.access.test-d.ts`.
 */

/** A group the caller is in now; `provider` where a rule of the identity provider put them there. */
export const ProfileGroupSchema = Schema.Struct({
  id: Schema.String,
  name: Schema.String,
  source: Schema.Literal('local', 'provider'),
  expires_at: Schema.NullOr(Schema.Number),
})
export type ProfileGroup = typeof ProfileGroupSchema.Type

/**
 * The caller's own account. `origin: 'provider'` signs in through the identity provider, which keeps its
 * name, address and password: they are shown read-only.
 */
export const AccessProfileSchema = Schema.Struct({
  email: Schema.NullOr(Schema.String),
  origin: Schema.Literal('local', 'provider'),
  provider: Schema.NullOr(Schema.String),
  provider_label: Schema.NullOr(Schema.String),
  expires_at: Schema.NullOr(Schema.Number),
  groups: Schema.Array(ProfileGroupSchema),
})
export type AccessProfile = typeof AccessProfileSchema.Type

export const AccessPrincipalSchema = Schema.Struct({
  id: Schema.String,
  login: Schema.NullOr(Schema.String),
  display_name: Schema.NullOr(Schema.String),
  system_administrator: Schema.Boolean,
  credential: Schema.Literal('session', 'token', 'implicit'),
  password_change_required: Schema.Boolean,
  /** Null for the single local user, who has no account. */
  profile: Schema.NullOr(AccessProfileSchema),
})

export const AccessNoticeSchema = Schema.Struct({
  at: Schema.Number,
  kind: Schema.String,
  detail: Schema.String,
})

export const MaskCellSchema = Schema.Struct({
  repository: Schema.String,
  space: Schema.NullOr(Schema.String),
  kind: Schema.String,
  type: Schema.String,
  read: Schema.Boolean,
  write: Schema.Boolean,
})
export type MaskCell = typeof MaskCellSchema.Type

export const ScopeMaskSchema = Schema.Struct({
  version: Schema.String,
  cells: Schema.Array(MaskCellSchema),
})
export type ScopeMask = typeof ScopeMaskSchema.Type

/** One role held on one scope. `engagement` null is every engagement, those added later included. */
export const GrantSchema = Schema.Struct({
  subject_kind: Schema.Literal('account', 'group'),
  subject_id: Schema.String,
  role: Schema.String,
  engagement: Schema.NullOr(Schema.String),
  space: Schema.NullOr(Schema.String),
  expires_at: Schema.NullOr(Schema.Number),
})
export type Grant = typeof GrantSchema.Type

export const PasswordRuleSchema = Schema.Struct({
  minimum_length: Schema.Number,
  maximum_length: Schema.Number,
  /** What a password must be beyond its length, each a sentence to show as it is. */
  conditions: Schema.Array(Schema.String),
})
export type PasswordRule = typeof PasswordRuleSchema.Type

export const AccessStateSchema = Schema.Struct({
  mode: Schema.Literal('none', 'required'),
  transport: Schema.Literal('http', 'https'),
  authenticated: Schema.Boolean,
  principal: Schema.NullOr(AccessPrincipalSchema),
  client_address: Schema.NullOr(Schema.String),
  notices: Schema.Array(AccessNoticeSchema),
  mask: Schema.NullOr(ScopeMaskSchema),
  sso: Schema.NullOr(Schema.Struct({
    label: Schema.String,
    password_login_for_everyone: Schema.Boolean,
  })),
  engagements: Schema.Array(Schema.String),
  /** The roles the caller holds, themselves and through their groups; null until the caller is known. */
  grants: Schema.NullOr(Schema.Struct({
    direct: Schema.Array(GrantSchema),
    through_groups: Schema.Array(GrantSchema),
  })),
  engagement: Schema.NullOr(Schema.String),
  /** What every new password is held to, as the server checks it: said under the field before typing. */
  password_rule: PasswordRuleSchema,
})
export type AccessState = typeof AccessStateSchema.Type
export type AccessNotice = typeof AccessNoticeSchema.Type

/** Whose password a usable link sets. */
export const PasswordLinkSchema = Schema.Struct({
  kind: Schema.Literal('invite', 'reset'),
  login: Schema.String,
})
export type PasswordLink = typeof PasswordLinkSchema.Type

/** Whether the deployment sends reset links by mail; it says nothing about the name asked for. */
export const PasswordResetRequestedSchema = Schema.Struct({
  delivery: Schema.Literal('mail', 'none'),
})
export type PasswordResetDelivery = typeof PasswordResetRequestedSchema.Type['delivery']

export const TokenScopeSchema = Schema.Struct({
  engagements: Schema.Array(Schema.String),
  write: Schema.Boolean,
  spaces: Schema.Array(Schema.String),
  assurance: Schema.Boolean,
  destructive: Schema.Boolean,
})

export const TokenAddressSchema = Schema.Struct({
  address: Schema.String,
  first_seen_at: Schema.Number,
  flagged: Schema.Boolean,
})

export const TokenSchema = Schema.Struct({
  id: Schema.String,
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
export type Token = typeof TokenSchema.Type

/** One page of the caller's tokens, by id. */
export const TokenListSchema = Schema.Struct({
  items: Schema.Array(TokenSchema),
  next_cursor: Schema.NullOr(Schema.String),
  total: Schema.Number,
})

export const MintedTokenSchema = Schema.Struct({ token: Schema.String, record: TokenSchema })
export type MintedToken = typeof MintedTokenSchema.Type

export const ClientSnippetSchema = Schema.Struct({
  id: Schema.String,
  title: Schema.String,
  language: Schema.String,
  text: Schema.String,
})
export type ClientSnippet = typeof ClientSnippetSchema.Type

export const ClientConfigurationSchema = Schema.Struct({ snippets: Schema.Array(ClientSnippetSchema) })

export const OAuthAuthorizationSchema = Schema.Struct({
  client_name: Schema.String,
  client_id: Schema.String,
  redirect_host: Schema.String,
  to_this_machine_only: Schema.Boolean,
  resource: Schema.String,
  scopes: Schema.Array(Schema.String),
})
export type OAuthAuthorization = typeof OAuthAuthorizationSchema.Type

export const OAuthAnswerSchema = Schema.Struct({ redirect_to: Schema.String })

/** One of the caller's own sessions; `current` is the one this page is using. */
export const SessionSchema = Schema.Struct({
  id: Schema.String,
  created_at: Schema.Number,
  last_seen_at: Schema.Number,
  current: Schema.Boolean,
})
export type Session = typeof SessionSchema.Type

export const SessionListSchema = Schema.Struct({
  items: Schema.Array(SessionSchema),
  next_cursor: Schema.NullOr(Schema.String),
  total: Schema.Number,
})

/** An MCP client the caller allowed on the consent page, until they disconnect it. */
export const ClientGrantSchema = Schema.Struct({
  id: Schema.String,
  client_id: Schema.String,
  client_name: Schema.String,
  resource: Schema.String,
  scopes: Schema.Array(Schema.String),
  approved_at: Schema.Number,
  usable_until: Schema.Number,
})
export type ClientGrant = typeof ClientGrantSchema.Type

export const ClientGrantListSchema = Schema.Struct({
  items: Schema.Array(ClientGrantSchema),
  next_cursor: Schema.NullOr(Schema.String),
  total: Schema.Number,
})

/** An account as anyone who administers may name it. */
export const AccountNameSchema = Schema.Struct({
  id: Schema.String,
  login: Schema.String,
  display_name: Schema.NullOr(Schema.String),
})
export type AccountName = typeof AccountNameSchema.Type

/** Somebody who administers a place: whom to ask for what it does not allow. */
export const AdministratorSchema = Schema.Struct({
  id: Schema.String,
  login: Schema.String,
  display_name: Schema.NullOr(Schema.String),
  system_administrator: Schema.Boolean,
})
export type Administrator = typeof AdministratorSchema.Type

/** Why one action is or is not allowed at a place: the roles that apply and the policies that decided. */
export const CellDecisionSchema = Schema.Struct({
  action: Schema.Literal('read', 'write'),
  permitted: Schema.Boolean,
  grants: Schema.Array(GrantSchema),
  policies: Schema.Array(Schema.String),
  reason: Schema.NullOr(Schema.String),
})
export type CellDecision = typeof CellDecisionSchema.Type

/** What an account may do at a place, and why. */
export const AccessExplanationSchema = Schema.Struct({
  subject: AccountNameSchema,
  engagement: Schema.String,
  space: Schema.NullOr(Schema.String),
  kind: Schema.NullOr(Schema.String),
  cells: Schema.Array(MaskCellSchema),
  grants: Schema.Array(GrantSchema),
  decisions: Schema.Array(CellDecisionSchema),
  administered_by: Schema.Array(AdministratorSchema),
})
export type AccessExplanation = typeof AccessExplanationSchema.Type
