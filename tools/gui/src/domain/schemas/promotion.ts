import { Schema } from 'effect'
import { AdviceFindingSchema, AdviceKindReadingSchema } from './entities'

export const PromotionConflictSchema = Schema.Struct({
  engagement_id: Schema.String,
  enterprise_id: Schema.String,
  artifact_type: Schema.String,
  engagement_name: Schema.String,
  enterprise_name: Schema.String,
  engagement_fields: Schema.Record({ key: Schema.String, value: Schema.Unknown }),
  enterprise_fields: Schema.Record({ key: Schema.String, value: Schema.Unknown }),
})
export type PromotionConflict = typeof PromotionConflictSchema.Type

export const PromotionDocumentConflictSchema = Schema.Struct({
  engagement_id: Schema.String,
  enterprise_id: Schema.String,
  doc_type: Schema.String,
  engagement_title: Schema.String,
  enterprise_title: Schema.String,
})
export type PromotionDocumentConflict = typeof PromotionDocumentConflictSchema.Type

export const PromotionDiagramConflictSchema = Schema.Struct({
  engagement_id: Schema.String,
  enterprise_id: Schema.String,
  diagram_type: Schema.String,
  engagement_name: Schema.String,
  enterprise_name: Schema.String,
})
export type PromotionDiagramConflict = typeof PromotionDiagramConflictSchema.Type

export const PromotionGroupMappingEntrySchema = Schema.Struct({
  engagement_slug: Schema.String,
  engagement_group_id: Schema.String,
  match_status: Schema.Literal('matched_by_id', 'conflict', 'new'),
  enterprise_slug: Schema.String,
  enterprise_group_id: Schema.NullOr(Schema.String),
})
export type PromotionGroupMappingEntry = typeof PromotionGroupMappingEntrySchema.Type

export const StructuralClosureEntitySchema = Schema.Struct({
  artifact_id: Schema.String,
  name: Schema.String,
  artifact_type: Schema.String,
})
export type StructuralClosureEntity = typeof StructuralClosureEntitySchema.Type

/** One selected junction/grouping whose meaning-carrying entities are missing from the
 * promotion selection — the GUI offers a one-action "include the missing entities" flow
 * from exactly this data. */
export const StructuralClosureRequirementSchema = Schema.Struct({
  entity_id: Schema.String,
  entity_name: Schema.String,
  kind: Schema.Literal('junction', 'grouping'),
  missing: Schema.Array(StructuralClosureEntitySchema),
})
export type StructuralClosureRequirement = typeof StructuralClosureRequirementSchema.Type

/** A viewpoint a promoted diagram or matrix is pinned to. `enterprise_version` null means it is not
 *  there at all — the case that forces a choice between promoting it alongside and repinning. */
export const PromotionViewpointDependencySchema = Schema.Struct({
  target_id: Schema.String,
  target_kind: Schema.String,
  slug: Schema.String,
  pinned_version: Schema.String,
  status: Schema.String,
  enterprise_version: Schema.NullOr(Schema.String),
})
export type PromotionViewpointDependency = typeof PromotionViewpointDependencySchema.Type

/** An artifact the selection references but does not include, and what needs it. */
export const PromotionMissingDependencySchema = Schema.Struct({
  artifact_id: Schema.String,
  name: Schema.String,
  record_type: Schema.String,
  required_by: Schema.String,
  kind: Schema.String,
})
export type PromotionMissingDependency = typeof PromotionMissingDependencySchema.Type

/** What a caller may state for a directed relation that leaves the promoted set. */
export const RelationChoiceSchema = Schema.Literal('downgrade', 'leave_behind')
export type RelationChoice = typeof RelationChoiceSchema.Type

/**
 * A relation a promoted entity owns whose target stays in the engagement, and what becomes of it.
 * `outcome` null means a choice among `choices` is owed, and the plan is not carried out until it is
 * stated. `stand_in` is the association a downgrade writes from the engagement entity.
 */
export const PromotionLeavingRelationSchema = Schema.Struct({
  connection_id: Schema.String,
  source_id: Schema.String,
  source_name: Schema.String,
  target_id: Schema.String,
  target_name: Schema.String,
  connection_type: Schema.String,
  choices: Schema.Array(RelationChoiceSchema),
  outcome: Schema.NullOr(Schema.Literal('rehome', 'downgrade', 'leave_behind')),
  stand_in: Schema.NullOr(Schema.String),
})
export type PromotionLeavingRelation = typeof PromotionLeavingRelationSchema.Type

export const EnterpriseGroupOptionSchema = Schema.Struct({
  slug: Schema.String,
  id: Schema.String,
  name: Schema.String,
})

/**
 * What a promotion would do, and every question it raises before it may proceed.
 *
 * Nothing here is optional now. Four of these lists were, and two were absent outright —
 * `viewpoint_dependencies` and `missing_dependencies`, the two that can make a promotion produce a
 * broken enterprise repository. An empty list and an uncomputed one have to be distinguishable, and
 * only one of them is representable when the key may be missing.
 */
export const PromotionPlanSchema = Schema.Struct({
  entity_id: Schema.String,
  entities_to_add: Schema.Array(Schema.String),
  conflicts: Schema.Array(PromotionConflictSchema),
  connection_ids: Schema.Array(Schema.String),
  already_in_enterprise: Schema.Array(Schema.String),
  warnings: Schema.Array(Schema.String),
  documents_to_add: Schema.Array(Schema.String),
  diagrams_to_add: Schema.Array(Schema.String),
  icons_to_add: Schema.Array(Schema.String),
  // Engagement icon → the enterprise icon with the same picture, which the promoted diagrams name instead.
  icons_held_by_picture: Schema.Record({ key: Schema.String, value: Schema.String }),
  doc_conflicts: Schema.Array(PromotionDocumentConflictSchema),
  diagram_conflicts: Schema.Array(PromotionDiagramConflictSchema),
  schema_errors: Schema.Array(Schema.String),
  structural_closure: Schema.Array(StructuralClosureRequirementSchema),
  group_mapping: Schema.Array(PromotionGroupMappingEntrySchema),
  available_enterprise_groups: Schema.Array(EnterpriseGroupOptionSchema),
  viewpoint_dependencies: Schema.Array(PromotionViewpointDependencySchema),
  missing_dependencies: Schema.Array(PromotionMissingDependencySchema),
  // Open advice on what would be promoted — shown so the promotion is made knowingly, never blocking. Typed as
  // an element's own advice is, and summarised one line per kind as the element's page summarises it.
  advice: Schema.Array(AdviceFindingSchema),
  advice_kinds: Schema.Array(AdviceKindReadingSchema),
  // Owned relations that leave the promoted set, each with its outcome. Never dropped unlisted.
  leaving_relations: Schema.Array(PromotionLeavingRelationSchema),
  // Selected artifacts the enterprise already holds while the engagement still holds the original: an
  // earlier promotion that did not complete. Executing replaces each with a reference.
  originals_to_replace: Schema.Array(Schema.String),
  // The digest of what this plan would do: sent back with the execution, which is refused where its own
  // plan differs.
  plan_digest: Schema.String,
})
export type PromotionPlan = typeof PromotionPlanSchema.Type

export const PromotionResultSchema = Schema.Struct({
  dry_run: Schema.Boolean,
  executed: Schema.Boolean,
  copied_files: Schema.Array(Schema.String),
  updated_files: Schema.Array(Schema.String),
  // How this repository now addresses what it promoted. The promoted artifact is no longer the
  // engagement's to edit, and these are what it edits instead — an edit of one records a change
  // awaiting review rather than writing.
  created_references: Schema.Array(Schema.String),
  // Each artifact the engagement's side concerned, by outcome: replaced by a reference, or still an original
  // (completed by promoting the same selection again).
  replacements: Schema.Array(Schema.Struct({
    artifact_id: Schema.String,
    kind: Schema.String,
    outcome: Schema.Literal('replaced', 'still_original'),
    reference_id: Schema.NullOr(Schema.String),
    reason: Schema.NullOr(Schema.String),
  })),
  verification_errors: Schema.Array(Schema.String),
  // The one to read after a failure: the promotion runs in a git worktree transaction, so saying the
  // enterprise repository was restored is what stops an operator cleaning up by hand.
  rolled_back: Schema.Boolean,
  // The digest of the plan the execution carried out.
  plan_digest: Schema.String,
  warnings: Schema.Array(Schema.String),
})
export type PromotionResult = typeof PromotionResultSchema.Type
