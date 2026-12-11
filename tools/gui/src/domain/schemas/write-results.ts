import { Schema } from 'effect'

const UnknownRecord = Schema.Record({ key: Schema.String, value: Schema.Unknown })

/**
 * One finding from the post-write verify. `details` and `actions` stay unknown maps because the rule
 * that raised the finding decides their keys — the server declares them open for the same reason.
 *
 * The three optionals are `optional(NullOr(…))` because the mutation responses do not omit nulls, so
 * the published schema permits either: an issue about the artifact as a whole has no `location`, and
 * most rules attach neither `details` nor `actions`.
 */
/**
 * The verifier's three severities. `advice` is a modelling heuristic that may be a deliberate choice:
 * it never blocks a write, and how prominently it is shown follows the element's status.
 */
export const VerificationSeveritySchema = Schema.Literal('error', 'warning', 'advice')
export type VerificationSeverity = typeof VerificationSeveritySchema.Type

export const VerificationIssueSchema = Schema.Struct({
  severity: VerificationSeveritySchema,
  code: Schema.String,
  message: Schema.String,
  location: Schema.optional(Schema.NullOr(Schema.String)),
  details: Schema.optional(Schema.NullOr(UnknownRecord)),
  actions: Schema.optional(Schema.NullOr(Schema.Array(UnknownRecord))),
})
export type VerificationIssue = typeof VerificationIssueSchema.Type

/**
 * Whether what a mutation wrote verifies. Was `Schema.Unknown`, which made every consumer re-derive
 * the shape defensively at the point of use — a cast in `CreateDiagramView`, two `isRecord` walks in
 * `ui/lib/errors.ts`. The server has always sent these four keys.
 */
export const WriteVerificationSchema = Schema.Struct({
  path: Schema.optional(Schema.NullOr(Schema.String)),
  file_type: Schema.optional(
    Schema.NullOr(Schema.Literal('entity', 'connection', 'diagram', 'document', 'icon', 'candidate-architecture')),
  ),
  valid: Schema.Boolean,
  issues: Schema.Array(VerificationIssueSchema),
})
export type WriteVerification = typeof WriteVerificationSchema.Type

/** The report of a write of one table's rows: its own findings, and a count of the document's others. */
export const TableWriteVerificationSchema = Schema.Struct({
  ...WriteVerificationSchema.fields,
  other_warnings: Schema.optional(Schema.NullOr(Schema.Number)),
})

export const WriteResultSchema = Schema.Struct({
  wrote: Schema.Boolean,
  path: Schema.String,
  artifact_id: Schema.String,
  content: Schema.NullOr(Schema.String),
  warnings: Schema.Array(Schema.String),
  verification: Schema.NullOr(WriteVerificationSchema),
})
export type WriteResult = typeof WriteResultSchema.Type

/**
 * Deleting a relation from the model takes it out of every diagram that draws it, in the same write; the
 * answer names those diagrams — what a dry run would redraw, or what a committed deletion redrew.
 */
export const ConnectionRemovalSchema = Schema.Struct({
  ...WriteResultSchema.fields,
  redrawn_diagrams: Schema.Array(Schema.Struct({ artifact_id: Schema.String, name: Schema.String })),
})
export type ConnectionRemoval = typeof ConnectionRemovalSchema.Type

/**
 * `deleted_diagram` is the sync's promise that it left the file alone — always `false`, because a
 * refresh never deletes, and reported so the guarantee is checkable rather than assumed. The handler
 * built its body without it, so the decoder had no reason to declare it either.
 */
export const SyncDiagramToModelResultSchema = Schema.Struct({
  ...WriteResultSchema.fields,
  removed_entity_ids: Schema.Array(Schema.String),
  removed_connection_ids: Schema.Array(Schema.String),
  deleted_diagram: Schema.Boolean,
})
export type SyncDiagramToModelResult = typeof SyncDiagramToModelResultSchema.Type
