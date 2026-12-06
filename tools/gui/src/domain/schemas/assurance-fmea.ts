import { Schema } from 'effect'

/**
 * Decoders for the FMEA projection of an analysis.
 *
 * The view declared these as three interfaces of its own. Two of them were looser than the route:
 * `element_name` and `element_type` were optional for a route that always sends them (empty when the
 * architecture model cannot describe the element, which is a value and not an absence), and
 * `dismissal` had both its fields optional.
 *
 * `indeterminate` is a member of the action-priority band, not an absence. That is the one confusion
 * this grid must never permit — an unrated cell reading as a low-priority one — so the vocabulary is
 * closed here and checked against what the backend publishes.
 */
export const ACTION_PRIORITIES = ['high', 'medium', 'low', 'indeterminate'] as const
export type ActionPriority = (typeof ACTION_PRIORITIES)[number]

export const ASSESSMENT_STATES = ['untouched', 'not-credible', 'recorded'] as const
export type AssessmentState = (typeof ASSESSMENT_STATES)[number]

/** One recorded judgement about a factor — the same shape whether it still applies or not. */
export const FmeaFactorAssessmentSchema = Schema.Struct({
  value: Schema.String,
  author: Schema.String,
  justification: Schema.String,
  // Occurrence only: the kinds of fact the judgement rests on, and whether it was recorded before its
  // author could tick any and so awaits review.
  cited_facts: Schema.optional(Schema.NullOr(Schema.Array(Schema.String))),
  awaits_review: Schema.optional(Schema.NullOr(Schema.Boolean)),
  // Stated, true, where its author may be shown less than the store holds.
  limited_view: Schema.optional(Schema.NullOr(Schema.Boolean)),
})

/** One factor's effective value. `value` is null where the factor has none a reader should act on —
 *  occurrence is asserted-only, so there is no derived value to fall back to. */
export const FmeaFactorSchema = Schema.Struct({
  value: Schema.NullOr(Schema.String),
  basis: Schema.String,
  // The digest of the model inputs the derived value came from. A judgement has to be filed against
  // it, because one filed against a basis that has since moved no longer applies.
  basis_digest: Schema.String,
  // The judgement the value *is*, where a person made one that still applies. Null for a derived
  // value: nobody asserted it, so there is no rationale to show.
  assessment: Schema.NullOr(FmeaFactorAssessmentSchema),
  superseded: Schema.NullOr(FmeaFactorAssessmentSchema),
})
export type FmeaFactor = typeof FmeaFactorSchema.Type

/** Both fields empty on a cell that was not dismissed. Dismissing is a judgement with an author and
 *  a reason, and it counts as coverage. */
export const FmeaCellDismissalSchema = Schema.Struct({
  by: Schema.String,
  reason: Schema.String,
})

/** One failure mode in its cell: its own state, factors and next action. */
export const FmeaFailureModeSchema = Schema.Struct({
  node_id: Schema.String,
  state: Schema.Literal(...ASSESSMENT_STATES),
  action_priority: Schema.Literal(...ACTION_PRIORITIES),
  occurrence_is_requested: Schema.Boolean,
  // A key of the answer's `next_actions`; '' when nothing would advance it.
  next_action_key: Schema.String,
  dismissal: FmeaCellDismissalSchema,
  // Names this failure mode's entry in the answer's `evidence` table. Null for a dismissed one.
  evidence_key: Schema.NullOr(Schema.String),
  factors: Schema.Record({ key: Schema.String, value: FmeaFactorSchema }),
})
export type FmeaFailureMode = typeof FmeaFailureModeSchema.Type

/** One (element, guideword) cell, and every failure mode written against it — none when untouched,
 *  more than one where more than one thing can go wrong at the same pair. */
export const FmeaCellSchema = Schema.Struct({
  guideword: Schema.String,
  state: Schema.Literal(...ASSESSMENT_STATES),
  action_priority: Schema.Literal(...ACTION_PRIORITIES),
  occurrence_is_requested: Schema.Boolean,
  next_action_key: Schema.String,
  failure_modes: Schema.Array(FmeaFailureModeSchema),
})
export type FmeaCell = typeof FmeaCellSchema.Type

/** One kind of fact about an element, as an occurrence judgement cites it: a sentence with a count, and
 *  the digest a judgement resting on it records. */
export const FmeaEvidenceRowSchema = Schema.Struct({
  kind: Schema.String,
  statement: Schema.String,
  count: Schema.Number,
  digest: Schema.String,
})
export type FmeaEvidenceRow = typeof FmeaEvidenceRowSchema.Type

/** One page of what the model already knows about one element (under one concern class, where that
 *  changes it). `rows` is what an author ticks, every row on every page; `fact_lines` is the instances
 *  behind them, one per line. Nothing in either is a rationale or a value to pre-fill. `total` counts
 *  every instance, and `next_cursor`, null on the last page, continues them through the failure mode's
 *  own factor read. A matrix page states the first page of each entry. */
export const FmeaOccurrenceEvidenceSchema = Schema.Struct({
  element_id: Schema.String,
  concern_class: Schema.String,
  fact_lines: Schema.String,
  rows: Schema.Array(FmeaEvidenceRowSchema),
  total: Schema.Number,
  next_cursor: Schema.NullOr(Schema.String),
})
export type FmeaOccurrenceEvidence = typeof FmeaOccurrenceEvidenceSchema.Type

/** The occurrence evidence of one failure mode, as its factor read states it: one page of facts. */
const FmeaFactorsEvidenceSchema = Schema.Struct({
  occurrence_evidence: Schema.NullOr(Schema.Struct({
    ...FmeaOccurrenceEvidenceSchema.fields,
    key: Schema.String,
  })),
})

/** One page of one failure mode's occurrence evidence, read from its own factor answer: the rows an
 *  author ticks, the instances on this page, and the cursor of the next. Empty, with no next page, where
 *  the failure mode has no element to know anything about. */
export interface EvidencePage { rows: readonly FmeaEvidenceRow[]; lines: string; nextCursor: string | null }

export const decodeFactorsEvidence = (body: unknown): EvidencePage => {
  const evidence = Schema.decodeUnknownSync(FmeaFactorsEvidenceSchema, { onExcessProperty: 'ignore' })(body)
    .occurrence_evidence
  return { rows: evidence?.rows ?? [], lines: evidence?.fact_lines ?? '', nextCursor: evidence?.next_cursor ?? null }
}

export const FmeaMatrixRowSchema = Schema.Struct({
  element_id: Schema.String,
  // Empty when the architecture model cannot describe the element. The row still exists, keyed by id.
  element_name: Schema.String,
  element_type: Schema.String,
  nominated_by: Schema.Array(Schema.String),
  cells: Schema.Array(FmeaCellSchema),
  // Both stated rather than one and a total: a dismissal counts as answered, so the split is the
  // coverage figure and deriving it from a length would get it wrong.
  answered_cells: Schema.Number,
  unanswered_cells: Schema.Number,
  worst_action_priority: Schema.NullOr(Schema.Literal(...ACTION_PRIORITIES)),
})
export type FmeaMatrixRow = typeof FmeaMatrixRowSchema.Type

/** One page of the matrix. `total` counts every row; `next_cursor` is null on the last page. The
 *  evidence and next-action sentences the page cites are stated once each, keyed. */
export const FmeaMatrixSchema = Schema.Struct({
  analysis_id: Schema.String,
  rows: Schema.Array(FmeaMatrixRowSchema),
  total: Schema.Number,
  next_cursor: Schema.NullOr(Schema.String),
  next_actions: Schema.Record({ key: Schema.String, value: Schema.String }),
  evidence: Schema.Record({ key: Schema.String, value: FmeaOccurrenceEvidenceSchema }),
  // Travels with the matrix: a recording surface offers the members of the scale and nothing else,
  // and restating an ordinal set whose order is load-bearing would be a second source of truth.
  occurrence_scale: Schema.Array(Schema.String),
})
export type FmeaMatrix = typeof FmeaMatrixSchema.Type

export const decodeFmeaMatrix = (body: unknown): FmeaMatrix =>
  Schema.decodeUnknownSync(FmeaMatrixSchema)(body)
