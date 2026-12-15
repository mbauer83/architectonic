import { Schema } from 'effect'
import { AuthoredGroupingSchema } from './authoredGroupingWire'
import { BaselineStandingSchema } from './baselineStanding'
import { DiagramLayoutSchema } from './diagramLayout'
import { HandDrawnSchema } from './handDrawn'
import { DiagramPurposeSchema, PurposeEntrySchema } from './purposeLines'
import { ViewpointApplicationSchema } from './viewpoints'
import { EntityContextConnectionSchema, RelationshipStandingSchema, dataTypeLineFields } from './connections'
import { EntityDisplayInfoSchema } from './entities'
import { pageFields } from './page'

export { AuthoredGroupingSchema, type AuthoredGroupingWire } from './authoredGroupingWire'

export const DiagramDetailSchema = Schema.Struct({
  artifact_id: Schema.String,
  artifact_type: Schema.String,
  name: Schema.String,
  diagram_type: Schema.String,
  version: Schema.String,
  status: Schema.String,
  record_type: Schema.Literal('diagram'),
  path: Schema.String,
  is_global: Schema.Boolean,
  baseline_standing: BaselineStandingSchema,
  group: Schema.optional(Schema.String),
  last_updated: Schema.optional(Schema.String),
  content_snippet: Schema.String,
  puml_source: Schema.String,
  /** Absent when nothing has been rendered yet. */
  rendered_filename: Schema.optional(Schema.String),
  entity_ids_used: Schema.optional(Schema.Array(Schema.String)),
  connection_ids_used: Schema.optional(Schema.Array(Schema.String)),
  diagram_entities: Schema.optional(Schema.Record({ key: Schema.String, value: Schema.Unknown })),
  /** The labelled boxes the diagram draws that the model does not hold. Read as well as written,
   * because an editor that could author one without seeing the existing ones would replace them. */
  authored_groupings: Schema.optional(Schema.Array(AuthoredGroupingSchema)),
  /** The diagram's stated layout, as stored. Not read by any view yet; a save that omits it keeps it. */
  layout: Schema.optional(DiagramLayoutSchema),
  /** The values the diagram states for its type's rendering options; absent where every one is at its default. */
  rendering_options: Schema.optional(Schema.Record({ key: Schema.String, value: Schema.String })),
  extra: Schema.optional(Schema.Record({ key: Schema.String, value: Schema.Unknown })),
  /** This diagram kind's own additions — a matrix's rendered body, and whatever a future kind
   * contributes. Absent for a kind that adds nothing. */
  type_extras: Schema.optional(Schema.Record({ key: Schema.String, value: Schema.Unknown })),
  viewpoint: Schema.optional(ViewpointApplicationSchema),
  /** Who the diagram itself says it is for and what it answers, as stored — what an editor sends back. */
  stakeholders: Schema.optional(Schema.Array(PurposeEntrySchema)),
  concerns: Schema.optional(Schema.Array(PurposeEntrySchema)),
  /** The purpose line shown: the diagram's own lists, each it does not state taken from its viewpoint. */
  purpose: Schema.optional(DiagramPurposeSchema),
  /** The revision of what a replacement replaces, as read: sent back as `base_revision`, so a diagram changed
   * since is refused (409) rather than written over. */
  revision: Schema.String,
  /** Why the diagram's picture is drawn by hand, which a save generating its body would discard: the
   * server's answer, `manual-layout` or what the picture draws that its generated picture would not. Absent
   * where the body is generated. */
  written_by_hand: Schema.optional(Schema.String),
  /** What only the hand-drawn picture has, by name; absent where generated or marked `manual-layout`. */
  hand_drawn: Schema.optional(HandDrawnSchema),
})
export type DiagramDetail = typeof DiagramDetailSchema.Type

// ── Matrix diagram ───────────────────────────────────────────────────────────

export const MatrixConnTypeConfigSchema = Schema.Struct({
  conn_type: Schema.String,
  active: Schema.Boolean,
})
export type MatrixConnTypeConfig = typeof MatrixConnTypeConfigSchema.Type

export const MatrixConfigSchema = Schema.Struct({
  artifact_id: Schema.String,
  name: Schema.String,
  status: Schema.String,
  version: Schema.String,
  keywords: Schema.Array(Schema.String),
  entity_ids: Schema.Array(Schema.String),
  // Present and null for a square matrix, never absent: the route emits both keys unconditionally, and
  // null says "no separate axis was authored" — a statement the absent case cannot make.
  from_entity_ids: Schema.NullOr(Schema.Array(Schema.String)),
  to_entity_ids: Schema.NullOr(Schema.Array(Schema.String)),
  conn_type_configs: Schema.Array(MatrixConnTypeConfigSchema),
  combined: Schema.Boolean,
  matrix_body: Schema.String,
})
export type MatrixConfig = typeof MatrixConfigSchema.Type

export const MatrixPreviewResultSchema = Schema.Struct({
  markdown: Schema.String,
})
export type MatrixPreviewResult = typeof MatrixPreviewResultSchema.Type

export const C4NavLinkSchema = Schema.Struct({
  diagram_id: Schema.String,
  diagram_name: Schema.String,
  diagram_type: Schema.String,
  scope_entity_id: Schema.optional(Schema.NullOr(Schema.String)),
})
export type C4NavLink = typeof C4NavLinkSchema.Type

/**
 * Where a C4 diagram sits among the others — on two axes rather than one depth.
 *
 * `current_level` orders *containment* altitude: 0 landscape, 1 system context, 2 container,
 * 3 component. It is null for a deployment view, which crosses that axis rather than extending it:
 * a deployment view shows the same containers a container view shows, placed on the technology that
 * hosts them, so it is neither above nor below anything. That relation is named in its own two
 * fields — `deployment_diagrams` from a logical view, `subject_diagrams` from a deployment one —
 * so neither direction has to be read as a parent or a child.
 */
export const C4NavigationSchema = Schema.Struct({
  current_level: Schema.NullOr(Schema.Number),
  scope_entity_id: Schema.NullOr(Schema.String),
  scope_entity_ids: Schema.Array(Schema.String),
  scope_entity_name: Schema.NullOr(Schema.String),
  scope_entity_names: Schema.Array(Schema.String),
  parent_diagrams: Schema.Array(C4NavLinkSchema),
  child_diagrams: Schema.Array(C4NavLinkSchema),
  deployment_diagrams: Schema.Array(C4NavLinkSchema),
  subject_diagrams: Schema.Array(C4NavLinkSchema),
})
export type C4Navigation = typeof C4NavigationSchema.Type

/** One entity as this diagram places it: the list row, plus the alias it is drawn under.
 *
 * A struct of its own rather than `EntitySummarySchema`, which is the *list* row and carries
 * several optional fields no diagram read fills. `display_alias` is required here because only a
 * diagram read resolves it. */
/** One correspondence an element on this diagram declares: what it means in the model.
 *
 * The kind travels with the target because it is the content of the statement — `represents` and
 * `traces-to` are different claims about the same pair. `name` is resolved by the route that already
 * holds every entity it could name; absent when the target resolves to nothing, which is a dangling
 * binding and should read as one. */
export const ElementCorrespondenceSchema = Schema.Struct({
  correspondence_kind: Schema.String,
  artifact_id: Schema.String,
  name: Schema.optional(Schema.String),
})
export type ElementCorrespondence = typeof ElementCorrespondenceSchema.Type

export const DiagramContextEntitySchema = Schema.Struct({
  artifact_id: Schema.String,
  artifact_type: Schema.String,
  name: Schema.String,
  version: Schema.String,
  status: Schema.String,
  domain: Schema.String,
  subdomain: Schema.String,
  is_global: Schema.Boolean,
  baseline_standing: BaselineStandingSchema,
  display_alias: Schema.String,
  /** What the element's box says on a picture — its display block's label, else its name — before
   * any label this diagram states for the instance. */
  element_label: Schema.String,
  bindings: Schema.optional(Schema.Array(ElementCorrespondenceSchema)),
  group: Schema.optional(Schema.String),
  specializations: Schema.Array(Schema.String),
  host_diagram_id: Schema.optional(Schema.String),
  conn_in: Schema.optional(Schema.Number),
  conn_sym: Schema.optional(Schema.Number),
  conn_out: Schema.optional(Schema.Number),
  last_updated: Schema.optional(Schema.String),
})
export type DiagramContextEntity = typeof DiagramContextEntitySchema.Type

/** One connection as this diagram draws it: the record, plus its rendered identity here.
 *
 * The aliases locate the drawn line in *this* file; `edge_key` is what a statement about this drawn
 * relation is filed under (the connection's id, or a held connection's id within the diagram) and is
 * passed back unread. `edge_label_override` is the label the author set for that edge — it belongs
 * to the diagram, not to the connection, since the same connection drawn twice can carry two labels. A connection
 * the diagram holds states more on its line: `label`, the role at each end, and `dataTypeLineFields`. */
export const DiagramContextConnectionSchema = Schema.Struct({
  artifact_id: Schema.String,
  source: Schema.String,
  target: Schema.String,
  conn_type: Schema.String,
  version: Schema.String,
  status: Schema.String,
  content_text: Schema.String,
  associated_entities: Schema.Array(Schema.String),
  source_name: Schema.String,
  target_name: Schema.String,
  source_alias: Schema.String,
  target_alias: Schema.String,
  edge_key: Schema.String,
  edge_label_override: Schema.optional(Schema.String),
  label: Schema.optional(Schema.String),
  src_role: Schema.optional(Schema.String),
  tgt_role: Schema.optional(Schema.String),
  ...dataTypeLineFields,
  src_multiplicity: Schema.optional(Schema.String),
  tgt_multiplicity: Schema.optional(Schema.String),
  specializations: Schema.Array(Schema.String),
  metadata: Schema.Record({ key: Schema.String, value: Schema.Unknown }),
  gar_artifact_id: Schema.optional(Schema.String),
  relationship_standing: Schema.optional(RelationshipStandingSchema),
})
export type DiagramContextConnection = typeof DiagramContextConnectionSchema.Type

/** Entities one hop further out than the last group. `hop` starts at 1 — hop 0 is what the
 * diagram already holds. */
export const HopSuggestionGroupSchema = Schema.Struct({
  hop: Schema.Number,
  items: Schema.Array(EntityDisplayInfoSchema),
})

/** One entity a model-backed diagram derived rather than the author placing it.
 *
 * `item_type` and `role` are the diagram-type module's vocabulary and are forwarded, never
 * interpreted. `role` is load-bearing all the same: the scope root arrives as `scope` and the
 * engine will not exclude it, so a checklist offering to uncheck it offers nothing. Both fields
 * were absent here and stripped on decode, which is why that has gone unnoticed. */
export const DerivedEntitySchema = Schema.Struct({
  id: Schema.String,
  name: Schema.String,
  item_type: Schema.String,
  role: Schema.String,
  excluded: Schema.Boolean,
})
export type DerivedEntity = typeof DerivedEntitySchema.Type

export const DiagramContextSchema = Schema.Struct({
  diagram: DiagramDetailSchema,
  entities: Schema.Array(DiagramContextEntitySchema),
  connections: Schema.Array(DiagramContextConnectionSchema),
  /** What the body calls each instance as it stands, by instance id — the entity's id for its base
   * drawing, the occurrence id for a further one. A hand-laid body may call an element something
   * its record does not, and an editor that regenerates the body on save has to know that. */
  drawn_labels: Schema.Record({ key: Schema.String, value: Schema.String }),
  candidate_connections: Schema.Array(EntityContextConnectionSchema),
  suggested_entities: Schema.Array(HopSuggestionGroupSchema),
  /** Source/target alias pairs the PUML actually draws — how a stated connection is told from
   * one that merely exists between two placed entities. */
  explicit_connection_pairs: Schema.Array(Schema.Tuple(Schema.String, Schema.String)),
  generation: Schema.Number,
  etag: Schema.String,
  /** This diagram kind's own additions — a C4 diagram's navigation, and whatever a future kind
   * contributes. Absent for a kind that adds nothing. */
  type_extras: Schema.optional(Schema.Record({ key: Schema.String, value: Schema.Unknown })),
  /** What a model-backed diagram's projection derives and the type it draws each as — the rows the
   * preview answers, so an editor groups them as the picture does before its first preview. Absent
   * for a kind that derives nothing. */
  derived_entities: Schema.optional(Schema.Array(DerivedEntitySchema)),
})
export type DiagramContext = typeof DiagramContextSchema.Type

/**
 * What an editor reads of the diagram a picture starts from: a stored diagram's membership, or a generated
 * view's (`artifact_id` empty). A diagram read answers all of it, so a diagram's context is a picture's.
 */
export const PictureStartSchema = Schema.Struct({
  artifact_id: Schema.String,
  name: Schema.String,
  diagram_type: Schema.String,
  entity_ids_used: Schema.optional(Schema.Array(Schema.String)),
  connection_ids_used: Schema.optional(Schema.Array(Schema.String)),
  diagram_entities: Schema.optional(Schema.Record({ key: Schema.String, value: Schema.Unknown })),
  authored_groupings: Schema.optional(Schema.Array(AuthoredGroupingSchema)),
  /** The rendering options the start is drawn with: the stored diagram's, or those a generated view states. */
  rendering_options: Schema.optional(Schema.Record({ key: Schema.String, value: Schema.String })),
  extra: Schema.optional(Schema.Record({ key: Schema.String, value: Schema.Unknown })),
})

/** A picture and everything its editor needs: a diagram's context, or a candidate's picture's. */
export const PictureContextSchema = Schema.Struct({ ...DiagramContextSchema.fields, diagram: PictureStartSchema })
export type PictureContext = typeof PictureContextSchema.Type

export const DiagramEntityDiscoverySchema = Schema.Struct({
  // One page of the search by rank; the connections and suggestions are the selection's, on every page.
  ...pageFields(EntityDisplayInfoSchema),
  candidate_connections: Schema.Array(EntityContextConnectionSchema),
  suggested_entities: Schema.Array(HopSuggestionGroupSchema),
})
export type DiagramEntityDiscovery = typeof DiagramEntityDiscoverySchema.Type

import { NamedBoxSchema } from './namedBox'
export { NamedBoxSchema, type NamedBox } from './namedBox'

export const DiagramPreviewResultSchema = Schema.Struct({
  puml: Schema.String,
  image: Schema.optional(Schema.String),
  warnings: Schema.Array(Schema.String),
  derived_entities: Schema.optional(Schema.Array(DerivedEntitySchema)),
  /** The groupings the previewed write would store, its box switches applied; what turning them did. */
  authored_groupings: Schema.optional(Schema.Array(AuthoredGroupingSchema)),
  boxes_written_down: Schema.Array(NamedBoxSchema),
  boxes_replaced: Schema.Array(NamedBoxSchema),
})
export type DiagramPreviewResult = typeof DiagramPreviewResultSchema.Type

/** How a reader can be offered colour for one attribute.
 *
 * `ramp` interpolates between two endpoints and needs an order — a number, a date, or an ordinal,
 * whose order the ontology declares. `palette` gives one colour per value and needs a bounded value
 * set with no inherent order. `none` is the honest answer for free text and for a list: a ramp over
 * prose means nothing and a palette over unbounded values is one colour per entity. */
export const AttributeColourKindSchema = Schema.Literal('ramp', 'palette', 'none')
export type AttributeColourKind = typeof AttributeColourKindSchema.Type

/** One attribute, as a reading control can offer it. There is no `printable` flag: every attribute
 * can be printed beside its entity whatever its colour, so a field true for every row would say
 * nothing. */
export const AttributeOfferSchema = Schema.Struct({
  name: Schema.String,
  declared_type: Schema.String,
  colour: AttributeColourKindSchema,
  /** The value set in declared order, for an attribute that has one. An ordinal's order *is* its
   * rank, so this doubles as the scale a ramp reads. */
  values: Schema.Array(Schema.String),
  /** How many of the drawn entities of this type carry a value. Zero is reported, not hidden — a
   * dropped row would say "this type has no such attribute", which is false. */
  present_on: Schema.Number,
  /** The member a schema declares as its `default` — what a reader sees on an element nobody has
   * assessed. It takes no place on the scale, so a control shows it apart from the graded members. */
  unset_value: Schema.optional(Schema.NullOr(Schema.String)),
  /** `{gradient: {member: '#rrggbb'}}` — each member's colour under each gradient a reader may pick.
   * Served rather than derived here: these swatches are the key to the picture, and two derivations
   * of one gradient are two chances to disagree. Every gradient at once, so switching costs no
   * round trip. */
  colour_by_gradient: Schema.optional(
    Schema.Record({ key: Schema.String, value: Schema.Record({ key: Schema.String, value: Schema.String }) }),
  ),
})
export type AttributeOffer = typeof AttributeOfferSchema.Type

/** One entity type, or one specialization of it, as it occurs on this diagram. A specialization is
 * its own row because it contributes its own attributes: two entities of one type carrying different
 * specializations do not offer the same set. */
export const TypeOfferSchema = Schema.Struct({
  entity_type: Schema.String,
  specialization: Schema.String,
  drawn: Schema.Number,
  attributes: Schema.Array(AttributeOfferSchema),
})
export type TypeOffer = typeof TypeOfferSchema.Type

/** One attribute more than one drawn row declares identically.
 *
 * Colouring is by attribute *name* and applies to every drawn entity that has one, so an attribute
 * several types share is a reading of the whole diagram. `on_rows` names those rows — as `type` or
 * `type/specialization` — because a reader weighing a global colouring needs to know over what. The
 * nested `present_on` counts entities diagram-wide, not the sum of the per-row counts. */
export const SharedAttributeOfferSchema = Schema.Struct({
  attribute: AttributeOfferSchema,
  on_rows: Schema.Array(Schema.String),
})
export type SharedAttributeOffer = typeof SharedAttributeOfferSchema.Type

export const DiagramAttributePanelSchema = Schema.Struct({
  /** How many model entities the diagram places, whatever their types declare. Needed because
   * dropping the attribute-less rows made "draws nothing" and "draws things that declare nothing"
   * identical to a reader of `types` alone — and the panel said the first about a diagram doing the
   * second. */
  drawn: Schema.Number,
  /** Whether a legend for this diagram would say anything. The control is offered only when it
   * would: a checkbox producing nothing is indistinguishable from one that failed. */
  can_explain_notation: Schema.Boolean,
  /** Whether the diagram's type can be coloured and printed on at all; false offers no attribute whatever the
   * drawn entities declare, and the panel says it is the type that does not offer it. */
  restyles_by_attribute: Schema.Boolean,
  /** What reads across the diagram, listed first. Its members still appear in their own `types`
   * entries, where the per-type presence count lives — the shared row is a shortcut, not a move. */
  shared: Schema.Array(SharedAttributeOfferSchema),
  /** Attribute names several rows declare *differently* — the same name as an integer on one type and
   * a string on another. Colouring by one is still global and would put two meanings on one scale, so
   * it is named rather than silently omitted from `shared`, where its absence would read as "nothing
   * else declares this". */
  disputed: Schema.Array(Schema.String),
  types: Schema.Array(TypeOfferSchema),
  /** The gradients a reader may spread an ordered value set along, the default first. Served so a
   * control offers exactly what the renderer accepts, rather than a list kept in step by hand. */
  gradients: Schema.optional(Schema.Array(Schema.String)),
})
export type DiagramAttributePanel = typeof DiagramAttributePanelSchema.Type
