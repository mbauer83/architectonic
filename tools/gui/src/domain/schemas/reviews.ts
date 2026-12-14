import { Schema } from 'effect'
import { pageFields } from './page'

/**
 * The review of what engagements propose to the enterprise repository, as the deployment holding authority
 * over it answers it (`/api/reviews`), and the notices a proposing engagement is shown of its rejected work
 * (`/api/change-notices`).
 *
 * A change is one artifact named by `kind` and `artifact_id`, never one composed string; its `digest` is what
 * it is on the branch, and a decision repeats it so nothing is decided that the reviewer did not see.
 */

export const ChangeKindSchema = Schema.Literal('entity', 'relation', 'document', 'diagram', 'icon', 'file')
export type ChangeKind = typeof ChangeKindSchema.Type

export const StandingSchema = Schema.Literal('open', 'upstream', 'moved_upstream', 'accepted', 'rejected')
export type Standing = typeof StandingSchema.Type

export const ChangeKeySchema = Schema.Struct({ kind: ChangeKindSchema, artifact_id: Schema.String })
export type ChangeKey = typeof ChangeKeySchema.Type

/** One field: what `main` says now (`before`) beside what the branch would make it say (`after`). */
export const ReviewedFieldSchema = Schema.Struct({
  field: Schema.String,
  before: Schema.NullOr(Schema.String),
  after: Schema.NullOr(Schema.String),
})

const changeSummaryFields = {
  kind: ChangeKindSchema,
  artifact_id: Schema.String,
  name: Schema.String,
  status: Schema.Literal('added', 'changed', 'removed'),
  standing: StandingSchema,
  digest: Schema.String,
  fields: Schema.Array(ReviewedFieldSchema),
}

export const ReviewedChangeSummarySchema = Schema.Struct(changeSummaryFields)

export const ReviewedChangeSchema = Schema.Struct({
  ...changeSummaryFields,
  needs: Schema.Array(ChangeKeySchema),
  needed_by: Schema.Array(ChangeKeySchema),
  moves_with: Schema.Array(ChangeKeySchema),
  /** Why it cannot be accepted; null where it can. */
  blocked_by: Schema.NullOr(Schema.String),
})
export type ReviewedChange = typeof ReviewedChangeSchema.Type

export const StandingCountsSchema = Schema.Struct({
  open: Schema.Number,
  moved_upstream: Schema.Number,
  accepted: Schema.Number,
  rejected: Schema.Number,
  upstream: Schema.Number,
})

export const DecidedChangeSchema = Schema.Struct({
  kind: ChangeKindSchema,
  artifact_id: Schema.String,
  name: Schema.String,
  digest: Schema.String,
})

export const ReviewDecisionSchema = Schema.Struct({
  decision_id: Schema.String,
  verdict: Schema.Literal('accept', 'reject'),
  decided_by: Schema.String,
  decided_at: Schema.String,
  reason: Schema.NullOr(Schema.String),
  commit: Schema.NullOr(Schema.String),
  changes: Schema.Array(DecidedChangeSchema),
})
export type ReviewDecision = typeof ReviewDecisionSchema.Type

const summaryFields = {
  review_id: Schema.String,
  branch: Schema.String,
  tip: Schema.String,
  engagement: Schema.String,
  submitted_by: Schema.String,
  submitted_at: Schema.String,
  counts: StandingCountsSchema,
  kinds: Schema.Record({ key: Schema.String, value: Schema.Number }),
}

export const OpenReviewSummarySchema = Schema.Struct({
  ...summaryFields,
  changes: Schema.Array(ReviewedChangeSummarySchema),
})
export type OpenReviewSummary = typeof OpenReviewSummarySchema.Type

export const ReviewListSchema = Schema.Struct({ ...pageFields(OpenReviewSummarySchema) })
export type ReviewList = typeof ReviewListSchema.Type

export const ReviewSchema = Schema.Struct({
  ...summaryFields,
  main: Schema.String,
  base: Schema.String,
  changes: Schema.Array(ReviewedChangeSchema),
  decisions: Schema.Array(ReviewDecisionSchema),
})
export type Review = typeof ReviewSchema.Type

export const DecidedChangeSummarySchema = Schema.Struct({
  kind: ChangeKindSchema,
  artifact_id: Schema.String,
  name: Schema.String,
  status: Schema.String,
  /** Whether an accept took it because a chosen change needs it. */
  included: Schema.Boolean,
})
export type DecidedChangeSummary = typeof DecidedChangeSummarySchema.Type

export const AcceptOutcomeSchema = Schema.Struct({
  review_id: Schema.String,
  dry_run: Schema.Boolean,
  main: Schema.String,
  commit: Schema.NullOr(Schema.String),
  decision_id: Schema.NullOr(Schema.String),
  closed: Schema.Boolean,
  accepted: Schema.Array(DecidedChangeSummarySchema),
  /** The relations dropped explicitly: rejected in the same act, and named in the proposer's notice. */
  dropped: Schema.Array(DecidedChangeSummarySchema),
  dropped_decision_id: Schema.NullOr(Schema.String),
})
export type AcceptOutcome = typeof AcceptOutcomeSchema.Type

export const RejectOutcomeSchema = Schema.Struct({
  review_id: Schema.String,
  decision_id: Schema.String,
  closed: Schema.Boolean,
  rejected: Schema.Array(DecidedChangeSummarySchema),
})
export type RejectOutcome = typeof RejectOutcomeSchema.Type

export const RejectedChangeSchema = Schema.Struct({
  kind: ChangeKindSchema,
  artifact_id: Schema.String,
  name: Schema.String,
  rejected_as: Schema.Literal('change', 'promotion'),
})

export const ChangeNoticeSchema = Schema.Struct({
  notice_id: Schema.String,
  /** False for a dismissed or expired notice, listed because its promotions can still be taken back. */
  shown: Schema.Boolean,
  /** Whether any promotion the notice names can still be taken back: false once each was taken back, or where
   *  the engagement holds the artifact by a later promotion. */
  take_back_left: Schema.Boolean,
  review_id: Schema.String,
  decided_by: Schema.String,
  decided_at: Schema.String,
  reason: Schema.String,
  expires_at: Schema.String,
  changes: Schema.Array(RejectedChangeSchema),
})
export type ChangeNotice = typeof ChangeNoticeSchema.Type

/** One promotion taken back: where the artifact lies again and what became of its relations. */
export const TakenBackPromotionSchema = Schema.Struct({
  artifact_id: Schema.String,
  kind: Schema.String,
  name: Schema.String,
  reference_id: Schema.String,
  restored_to: Schema.String,
  origin: Schema.Literal('recorded', 'history', 'enterprise_path'),
  relations_restored: Schema.Array(Schema.String),
  stand_ins_removed: Schema.Array(Schema.String),
  not_restored: Schema.Array(Schema.Struct({ connection_id: Schema.String, reason: Schema.String })),
  removed_from_enterprise_checkout: Schema.Boolean,
})
export type TakenBackPromotion = typeof TakenBackPromotionSchema.Type

/** What taking the rejected promotions of a notice back did, or as a dry run would do. */
export const TakeBackOutcomeSchema = Schema.Struct({
  notice_id: Schema.String,
  dry_run: Schema.Boolean,
  executed: Schema.Boolean,
  taken_back: Schema.Array(TakenBackPromotionSchema),
  skipped: Schema.Array(Schema.Struct({ artifact_id: Schema.String, reason: Schema.String })),
  verification_errors: Schema.Array(Schema.String),
  /** Whether the notice goes with the act because nothing else on it is left; as a dry run, whether it would. */
  notice_dismissed: Schema.Boolean,
})
export type TakeBackOutcome = typeof TakeBackOutcomeSchema.Type

/** A reference that resolves to nothing the enterprise holds and is kept, because the rejected promotion it
 * stands for can still be taken back under `notice_id`. */
export const ReferenceAwaitingTakeBackSchema = Schema.Struct({
  reference_id: Schema.String,
  notice_id: Schema.String,
  notice_shown: Schema.Boolean,
  restore_from: Schema.String,
})

/** One removal a cleanup of broken references makes, or as a dry run would make. */
export const BrokenReferenceActionSchema = Schema.Struct({
  action: Schema.String,
  path: Schema.String,
  artifact_id: Schema.optional(Schema.NullOr(Schema.String)),
  detail: Schema.optional(Schema.NullOr(Schema.String)),
})

/** What a cleanup of broken references found, and what it did about it; `dry_run` is echoed. */
export const BrokenReferenceCleanupSchema = Schema.Struct({
  dry_run: Schema.Boolean,
  broken_grfs: Schema.Array(Schema.String),
  awaiting_take_back: Schema.Array(ReferenceAwaitingTakeBackSchema),
  actions: Schema.Array(BrokenReferenceActionSchema),
  executed: Schema.Boolean,
  errors: Schema.Array(Schema.String),
  enterprise_behind: Schema.NullOr(Schema.Number),
})
export type BrokenReferenceCleanup = typeof BrokenReferenceCleanupSchema.Type

export const ChangeNoticeListSchema = Schema.Struct({ ...pageFields(ChangeNoticeSchema) })
export type ChangeNoticeList = typeof ChangeNoticeListSchema.Type

/** A change as a decision names it: as the reviewer read it. */
export interface ChangeChoice {
  readonly kind: ChangeKind
  readonly artifact_id: string
  readonly digest: string
}
