import { Schema } from 'effect'
import { TakenBackPromotionSchema } from './reviews'

export const SyncLifecycleSchema = Schema.Literal('synced', 'accumulating', 'pending')
export type SyncLifecycle = typeof SyncLifecycleSchema.Type

export const SyncHealthReasonSchema = Schema.Literal(
  'fetch_failed',
  'upstream_missing',
  'diverged',
  'sync_state_unknown',
  'state_file_corrupt',
  'repository_uninitialized',
)
export type SyncHealthReason = typeof SyncHealthReasonSchema.Type

export const SyncHealthSchema = Schema.Struct({
  reason: SyncHealthReasonSchema,
  message: Schema.String,
  observed_at: Schema.String,
})
export type SyncHealth = typeof SyncHealthSchema.Type

export const BlockKindSchema = Schema.Literal('none', 'read_only', 'sync_in_progress', 'sync_health')
export type BlockKind = typeof BlockKindSchema.Type

export const DeniedIntentSchema = Schema.Struct({
  denied: Schema.Boolean,
  code: Schema.NullOr(Schema.String),
})
export type DeniedIntent = typeof DeniedIntentSchema.Type

/** Per-intent authority projection, composed fresh by the backend on every
 * status request — never cached, never derived client-side from SSE. `denied_operations` is the same
 * decision for every named operation of the backend's operation catalog (`domain/permissions`). */
export const SyncAuthoritySchema = Schema.Struct({
  block_kind: BlockKindSchema,
  blocked_reason: Schema.NullOr(SyncHealthReasonSchema),
  blocked_message: Schema.NullOr(Schema.String),
  denied_intents: Schema.Record({ key: Schema.String, value: DeniedIntentSchema }),
  denied_operations: Schema.Record({ key: Schema.String, value: DeniedIntentSchema }),
})
export type SyncAuthority = typeof SyncAuthoritySchema.Type

/** How a clone's checked-out branch stands against the branch it tracks, as that was last fetched.
 * `ahead` counts commits nobody has published, `behind` commits the remote holds that the clone does not. */
export const UpstreamStandingSchema = Schema.Struct({
  upstream: Schema.String,
  ahead: Schema.Number,
  behind: Schema.Number,
})
export type UpstreamStanding = typeof UpstreamStandingSchema.Type

export const EngagementSyncStatusSchema = Schema.Struct({
  has_uncommitted_changes: Schema.Boolean,
  // Null where the engagement is not its own repository or tracks no branch.
  upstream: Schema.NullOr(UpstreamStandingSchema),
})
export type EngagementSyncStatus = typeof EngagementSyncStatusSchema.Type

export const EnterpriseSyncStatusSchema = Schema.Struct({
  status: SyncLifecycleSchema,
  label: Schema.String,
  branch: Schema.NullOr(Schema.String),
  branch_tip: Schema.NullOr(Schema.String),
  pushed_at: Schema.NullOr(Schema.String),
  commits_behind: Schema.NullOr(Schema.Number),
  commits_ahead: Schema.optional(Schema.NullOr(Schema.Number)),
  has_uncommitted_changes: Schema.Boolean,
  // The clone against the branch it tracks; ahead on main blocks enterprise sync.
  upstream: Schema.NullOr(UpstreamStandingSchema),
  health: Schema.NullOr(SyncHealthSchema),
  // While pending: the platform's page for opening the pull request. Absent otherwise.
  review_url: Schema.optional(Schema.NullOr(Schema.String)),
})
export type EnterpriseSyncStatus = typeof EnterpriseSyncStatusSchema.Type

export const SyncStatusSchema = Schema.Struct({
  engagement: Schema.NullOr(EngagementSyncStatusSchema),
  enterprise: Schema.NullOr(EnterpriseSyncStatusSchema),
  authority: SyncAuthoritySchema,
})
export type SyncStatus = typeof SyncStatusSchema.Type

export const SyncSaveResultSchema = Schema.Struct({
  ok: Schema.Boolean,
  commit: Schema.optional(Schema.String),
  pushed: Schema.optional(Schema.Boolean),
  message: Schema.optional(Schema.String),
  branch: Schema.optional(Schema.String),
  already_submitted: Schema.optional(Schema.Boolean),
  review_url: Schema.optional(Schema.String),
})
export type SyncSaveResult = typeof SyncSaveResultSchema.Type

/** A promotion among the changes a withdrawal discards, which the withdrawal takes back. */
export const WithdrawnPromotionSchema = Schema.Struct({
  artifact_id: Schema.String,
  kind: Schema.String,
  name: Schema.String,
})

/** A promotion a withdrawal could not take back, or a relation of one it could not restore, and why. */
export const NotTakenBackSchema = Schema.Struct({
  artifact_id: Schema.String,
  reason: Schema.String,
  relation: Schema.optional(Schema.String),
})

/**
 * What withdrawing the enterprise working branch discarded, and what became of the promotions among the
 * discarded changes: each is taken back into the engagement in the same act. With `dry_run`, the
 * promotions it would take back, and nothing done.
 */
export const EnterpriseWithdrawalSchema = Schema.Struct({
  ok: Schema.Boolean,
  discarded_branch: Schema.String,
  dry_run: Schema.Boolean,
  promotions_to_take_back: Schema.Array(WithdrawnPromotionSchema),
  taken_back: Schema.Array(TakenBackPromotionSchema),
  not_taken_back: Schema.Array(NotTakenBackSchema),
})
export type EnterpriseWithdrawal = typeof EnterpriseWithdrawalSchema.Type

/**
 * One artifact with uncommitted changes, every file change that touches it merged in.
 *
 * Merged deliberately: an entity and its outgoing-connections file are two files and one artifact, so
 * listing them separately would ask the author to reason about a file layout the rest of the product
 * hides. `changes` gains `"connections"` when the outgoing file moved.
 *
 * `scratchpad` and `file` are not model artifacts and are listed because a save commits them: a
 * `file` is content the layout gives no kind, such as repository configuration, and its
 * `artifact_id` is its path within the repository.
 */
export const SyncChangedArtifactSchema = Schema.Struct({
  artifact_id: Schema.String,
  name: Schema.String,
  record_type: Schema.Literal('entity', 'diagram', 'document', 'icon', 'candidate-architecture', 'scratchpad', 'file'),
  // Null for an artifact whose frontmatter names none — a connections-only change is attributed to
  // its source entity, which this code has not read.
  artifact_type: Schema.NullOr(Schema.String),
  file_status: Schema.Literal('added', 'deleted', 'modified'),
  changes: Schema.Array(Schema.String),
})
export type SyncChangedArtifact = typeof SyncChangedArtifactSchema.Type

/** `repo` is closed: the handler treats everything that is not `enterprise` as the engagement repo,
 *  so an unrecognised name used to be answered with the wrong repository's changes. */
export const SyncChangesSchema = Schema.Struct({
  repo: Schema.Literal('engagement', 'enterprise'),
  artifacts: Schema.Array(SyncChangedArtifactSchema),
})
export type SyncChanges = typeof SyncChangesSchema.Type
