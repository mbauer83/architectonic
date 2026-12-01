import { Schema } from 'effect'
import { AdministratorSchema, GrantSchema } from './access'
import { page } from './accessAdministration'

/**
 * The engagements a deployment serves, and attaching, upgrading and detaching one. System administrators
 * only. No field is a path on the server's disk: a folder source is named relative to the engagements
 * directory, and a finding's path is inside the repository.
 *
 * Held against the generated OpenAPI types in `openapi.contract.accessAdministration.test-d.ts`.
 */

/** An engagement this deployment serves: its address, where it came from, its spaces and administrators. */
export const EngagementSchema = Schema.Struct({
  name: Schema.String,
  address: Schema.String,
  origin: Schema.Literal('start', 'attached'),
  source: Schema.NullOr(Schema.String),
  read_only: Schema.Boolean,
  /** Attached in an older format and not served until its upgrade is accepted. */
  pending_upgrade: Schema.Boolean,
  /** Its upgrade is pushed to `branch` and waits to be merged upstream; served read-only until then. */
  awaiting_merge: Schema.NullOr(Schema.Struct({ branch: Schema.String, commit: Schema.String, since: Schema.Number })),
  format_contract: Schema.NullOr(Schema.String),
  spaces: Schema.Array(Schema.String),
  administrators: Schema.Array(AdministratorSchema),
  attached_at: Schema.NullOr(Schema.Number),
  attached_by: Schema.NullOr(Schema.String),
})
export type Engagement = typeof EngagementSchema.Type
export const EngagementPageSchema = page(EngagementSchema)

/** What looking at a repository found, before anything is attached; `digest` names what was looked at. */
export const EngagementCheckSchema = Schema.Struct({
  name: Schema.String,
  source: Schema.String,
  outcome: Schema.Literal('current', 'upgradable', 'findings', 'refused'),
  read_only: Schema.Boolean,
  digest: Schema.String,
  format: Schema.Struct({
    product: Schema.String,
    recorded: Schema.NullOr(Schema.String),
    standing: Schema.Literal('current', 'upgradable', 'too_new', 'invalid'),
    reason: Schema.NullOr(Schema.String),
    upgrade_steps: Schema.Array(Schema.String),
  }),
  findings: Schema.Array(Schema.Struct({
    kind: Schema.Literal('symlink_outside', 'too_large', 'access_files', 'git_configuration_inert'),
    path: Schema.String,
    detail: Schema.String,
    refuses: Schema.Boolean,
  })),
})
export type EngagementCheck = typeof EngagementCheckSchema.Type

/** What detaching an engagement would end. */
export const EngagementDetachPreviewSchema = Schema.Struct({
  name: Schema.String,
  spaces: Schema.Array(Schema.String),
  groups: Schema.Array(Schema.String),
  roles: Schema.Array(GrantSchema),
  tokens: Schema.Number,
})
export type EngagementDetachPreview = typeof EngagementDetachPreviewSchema.Type

/** What upgrading a read-only engagement's repository would change, step by step and file by file. */
export const UpgradeReviewSchema = Schema.Struct({
  name: Schema.String,
  from_format: Schema.NullOr(Schema.String),
  to_format: Schema.String,
  digest: Schema.String,
  steps: Schema.Array(Schema.Struct({
    step_id: Schema.String,
    description: Schema.String,
    files: Schema.Array(Schema.Struct({ path: Schema.String, diff: Schema.String })),
  })),
})
export type UpgradeReview = typeof UpgradeReviewSchema.Type

export const UpgradeDecisionSchema = Schema.Struct({
  decision: Schema.Literal('accept', 'reject'),
  read_only: Schema.Boolean,
  published: Schema.NullOr(Schema.Literal('pushed', 'branch', 'local', 'nothing')),
  branch: Schema.NullOr(Schema.String),
})
export type UpgradeDecisionMade = typeof UpgradeDecisionSchema.Type

/** What a space holds: one content group of an engagement (`kind` and `group`), or with neither, the engagement. */
export const SpaceMemberSchema = Schema.Struct({
  engagement: Schema.String,
  kind: Schema.NullOr(Schema.Literal('entity', 'diagram', 'document')),
  group: Schema.NullOr(Schema.String),
})
export type SpaceMember = typeof SpaceMemberSchema.Type

/** A space: content of one or several engagements that roles are given on as one place. */
export const SpaceSchema = Schema.Struct({
  id: Schema.String,
  name: Schema.String,
  description: Schema.String,
  members: Schema.Array(SpaceMemberSchema),
  roles_assigned: Schema.Number,
})
export type Space = typeof SpaceSchema.Type
export const SpacePageSchema = page(SpaceSchema)
