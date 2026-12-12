import { Schema } from 'effect'
import { BaselineStandingSchema } from './baselineStanding'
import { pageFields } from './page'

export const DiagramSummarySchema = Schema.Struct({
  artifact_id: Schema.String,
  name: Schema.String,
  diagram_type: Schema.String,
  version: Schema.String,
  status: Schema.String,
  // Nullable rather than merely absent: the diagram list is served permissively, so an ungrouped
  // diagram arrives as `group: null` and a decoder accepting only absence dropped the row.
  group: Schema.optional(Schema.NullOr(Schema.String)),
  is_global: Schema.Boolean,
  baseline_standing: BaselineStandingSchema,
  last_updated: Schema.optional(Schema.NullOr(Schema.String)),
})
export type DiagramSummary = typeof DiagramSummarySchema.Type

export const DiagramListSchema = Schema.Struct({
  ...pageFields(DiagramSummarySchema),
})
export type DiagramList = typeof DiagramListSchema.Type

/** What reading a diagram of one type offers, as its type declares it (`ReadingOffer` on the server). */
export const ReadingOfferSchema = Schema.Struct({
  /** What a reach follows on a diagram of the type, in a sentence the reader is shown. */
  reach: Schema.String,
  /** Whether the picture can show the flow along what a reach crossed. */
  flow: Schema.Boolean,
  /** The type's own connection kinds a reach follows; null where it follows every relation drawn. */
  follows: Schema.NullOr(Schema.Array(Schema.String)),
})
export type ReadingOffer = typeof ReadingOfferSchema.Type

export const DiagramTypeSummarySchema = Schema.Struct({
  key: Schema.String,
  label: Schema.String,
  description: Schema.String,
  /** Whether a candidate architecture may be drawn on a diagram of this type; the server refuses one that is not. */
  hosts_candidates: Schema.Boolean,
  /** Whether a diagram of this type may draw an element again, and label each drawing on its own. */
  draws_occurrences: Schema.Boolean,
  /** Whether a diagram of this type is arranged on the canvas; the layout writes refuse one that is not. */
  arranges_on_canvas: Schema.Boolean,
  /** Whether a diagram of this type has its own content edited on its page by part commands. */
  edits_content_on_canvas: Schema.Boolean,
  /** Whether a diagram of this type may be exported as a portable file that reads without a backend. */
  leaves_as_portable_file: Schema.Boolean,
  /** What reading a diagram of this type offers; null where the type draws nothing to follow. */
  reading: Schema.NullOr(ReadingOfferSchema),
})
export type DiagramTypeSummary = typeof DiagramTypeSummarySchema.Type

/** `entity_type` and `entity_class` are always sent and null where the source names the other kind —
 *  they were `optional` here, so "maps from a class, not a type" read as "field absent". */
export const MappingSourceSpecSchema = Schema.Struct({
  ontology: Schema.String,
  entity_type: Schema.NullOr(Schema.String),
  entity_class: Schema.NullOr(Schema.String),
  transparent: Schema.Boolean,
})
export type MappingSourceSpec = typeof MappingSourceSpecSchema.Type

export const PermittedMappingSpecSchema = Schema.Struct({
  entity_types: Schema.Array(Schema.String),
  entity_classes: Schema.Array(Schema.String),
  sources: Schema.Array(MappingSourceSpecSchema),
})
export type PermittedMappingSpec = typeof PermittedMappingSpecSchema.Type

export const DiagramOwnEntityTypePropertySpecSchema = Schema.Struct({
  name: Schema.String,
  // A JSON Schema fragment: its keywords are that specification's, not this surface's.
  schema: Schema.Record({ key: Schema.String, value: Schema.Unknown }),
  required: Schema.Boolean,
})
export type DiagramOwnEntityTypePropertySpec = typeof DiagramOwnEntityTypePropertySpecSchema.Type

/** One editable descriptive-metadata field of a diagram-only entity type, with the input widget
 * an editor should render for it. The single source is the diagram type's config — never hardcoded
 * field lists in the panels. */
export const EditableMetadataFieldSchema = Schema.Struct({
  field: Schema.String,
  control: Schema.String,
})
export type EditableMetadataField = typeof EditableMetadataFieldSchema.Type

export const EditableMetadataSpecSchema = Schema.Struct({
  entity: Schema.Array(EditableMetadataFieldSchema),
  subparts: Schema.Record({ key: Schema.String, value: Schema.Array(EditableMetadataFieldSchema) }),
})
export type EditableMetadataSpec = typeof EditableMetadataSpecSchema.Type

export const PermittedRelationshipSchema = Schema.Struct({
  source_type: Schema.String,
  target_type: Schema.String,
  connection_type: Schema.String,
})

/** `cardinality_max` null means unbounded. */
export const RequiredConnectionSchema = Schema.Struct({
  connection_type: Schema.String,
  target: Schema.String,
  cardinality_min: Schema.Number,
  cardinality_max: Schema.NullOr(Schema.Number),
})

/**
 * One construct a diagram type owns rather than borrowing from the model.
 *
 * This schema described ten of the eighteen fields the route sends, and declared two of those ten
 * optional though it always sends them. The eight it omitted are the ones that govern authoring:
 * `identity_scope` decides whether editing one diagram can affect another, and
 * `permitted_connections` is what a construct may legally connect to — invisible to a client that had
 * decoded the config successfully.
 *
 * `permitted_connections` used to arrive as `{"_rules": [...]}`, the private field of a domain
 * dataclass serialised by `asdict`. It is a list of triples now, projected through the set's public
 * reading.
 */
export const DiagramOwnEntityTypeUiConfigSchema = Schema.Struct({
  entity_type: Schema.String,
  label: Schema.String,
  plural: Schema.String,
  min: Schema.Number,
  max: Schema.NullOr(Schema.Number),
  permitted_mappings: PermittedMappingSpecSchema,
  mapping_required: Schema.Boolean,
  classes: Schema.Array(Schema.String),
  create_when: Schema.String,
  never_create_when: Schema.String,
  properties: Schema.Array(DiagramOwnEntityTypePropertySpecSchema),
  permitted_connections: Schema.Array(PermittedRelationshipSchema),
  required_connections: Schema.Array(RequiredConnectionSchema),
  // Null where nothing is managed, as against an empty list meaning "managed, nothing yet".
  managed_fields: Schema.NullOr(Schema.Array(Schema.Array(Schema.String))),
  identity_scope: Schema.Literal('diagram', 'workspace'),
  id_prefix: Schema.NullOr(Schema.String),
  include_in_global_search: Schema.Boolean,
  editable_metadata: EditableMetadataSpecSchema,
})
export type DiagramOwnEntityTypeUiConfig = typeof DiagramOwnEntityTypeUiConfigSchema.Type

export const DiagramTypeUiConfigSchema = Schema.Struct({
  label: Schema.String,
  description: Schema.String,
  entity_search_filter: Schema.Boolean,
  diagram_only_types: Schema.Array(DiagramOwnEntityTypeUiConfigSchema),
  type_ui_slots: Schema.Record({ key: Schema.String, value: Schema.String }),
  primitive_types: Schema.Array(Schema.String),
  /** The icon presentations this type draws; empty when it draws none, so the editor offers no icon controls. */
  icon_styles: Schema.Array(Schema.Literal('badge', 'figure')),
})
export type DiagramTypeUiConfig = typeof DiagramTypeUiConfigSchema.Type

export const DatatypeClassifierInfoSchema = Schema.Struct({
  type_id: Schema.String,
  label: Schema.String,
  kind: Schema.String,
  scope: Schema.String,
  host_diagram_id: Schema.String,
})
export type DatatypeClassifierInfo = typeof DatatypeClassifierInfoSchema.Type

export const DatatypeTypeCatalogSchema = Schema.Struct({
  generation: Schema.Number,
  primitives: Schema.Array(Schema.String),
  classifiers: Schema.Array(DatatypeClassifierInfoSchema),
  next_cursor: Schema.NullOr(Schema.String),
})
export type DatatypeTypeCatalog = typeof DatatypeTypeCatalogSchema.Type

export const DatatypeTypeUsageSchema = Schema.Struct({
  diagram_id: Schema.String,
  classifier_local_id: Schema.String,
  attr_name: Schema.String,
})

export const DatatypeTypeUsagesSchema = Schema.Struct({
  type_id: Schema.String,
  ...pageFields(DatatypeTypeUsageSchema),
})
export type DatatypeTypeUsages = typeof DatatypeTypeUsagesSchema.Type

export const AllocatedIdentifierSchema = Schema.Struct({ id: Schema.String })
export type AllocatedIdentifier = typeof AllocatedIdentifierSchema.Type

// ── Ontology ──────────────────────────────────────────────────────────────────

export const OntologyClassificationSchema = Schema.Struct({
  source_type: Schema.String,
  outgoing: Schema.Record({ key: Schema.String, value: Schema.Array(Schema.String) }),
  incoming: Schema.Record({ key: Schema.String, value: Schema.Array(Schema.String) }),
  symmetric: Schema.Record({ key: Schema.String, value: Schema.Array(Schema.String) }),
})
export type OntologyClassification = typeof OntologyClassificationSchema.Type

/** Which relationship types hold directly between a pair of types and which the ontology derives. A
 * derived one names the direct relationships it follows from and says whether a model may store it. */
export const PairDerivationSchema = Schema.Struct({
  direct: Schema.Array(Schema.String),
  derived: Schema.Array(
    Schema.Struct({
      connection_type: Schema.String,
      storable: Schema.Boolean,
      routes: Schema.Array(Schema.String),
    }),
  ),
})

export const OntologyPairSchema = Schema.Struct({
  source_type: Schema.String,
  target_type: Schema.String,
  connection_types: Schema.Array(Schema.String),
  symmetric: Schema.Array(Schema.String),
  // Always present: the pair route builds it for every permitted type, with null where the ontology
  // assigns no kind. Optional here described a response the route does not send.
  relationship_kind_map: Schema.Record({
    key: Schema.String,
    value: Schema.NullOr(Schema.String),
  }),
  derivation: PairDerivationSchema,
})
export type OntologyPair = typeof OntologyPairSchema.Type

// ── Diagram refs ─────────────────────────────────────────────────────────────

/** A diagram that draws a given thing — a source/target pair, or one entity.
 *
 * One schema for one concept, mirroring the single `DiagramReference` DTO. The entity page's "drawn in
 * diagrams" list nearly declared a second with the same meaning and a different id field.
 *
 * `diagram_type` and `status` are what let a reader weigh the reference: a draft diagram drawing the
 * thing is a weaker statement than an active one. */
export const DiagramRefSchema = Schema.Struct({
  artifact_id: Schema.String,
  name: Schema.String,
  diagram_type: Schema.String,
  status: Schema.String,
})
export type DiagramRef = typeof DiagramRefSchema.Type

export const DiagramRefsSchema = Schema.Array(DiagramRefSchema)
export type DiagramRefs = typeof DiagramRefsSchema.Type

/**
 * The response envelope, named here rather than assembled at the call site.
 *
 * `getDiagramRefs` built `Schema.Struct({ items: DiagramRefsSchema })` inline and mapped `.items`
 * away, so the shape the server actually sends existed only as an anonymous expression inside an
 * adapter — nothing the contract-coverage check could hold against
 * `DiagramReferenceListResponse`, and the bare array beside it looked like the response while being
 * only its contents.
 */
export const DiagramRefListSchema = Schema.Struct({
  items: DiagramRefsSchema,
  next_cursor: Schema.NullOr(Schema.String),
  total: Schema.Number,
})
export type DiagramRefList = typeof DiagramRefListSchema.Type
