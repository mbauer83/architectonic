import { Schema } from 'effect'

/** What a deployment lacks to carry out a review of the enterprise repository, and how it is provided. */
export const MissingReviewCapabilitySchema = Schema.Struct({
  capability: Schema.String,
  remedy: Schema.String,
  message: Schema.String,
})
export type MissingReviewCapability = typeof MissingReviewCapabilitySchema.Type

export const ServerInfoSchema = Schema.Struct({
  admin_mode: Schema.Boolean,
  read_only: Schema.Boolean,
  engagement_root: Schema.NullOr(Schema.String),
  enterprise_root: Schema.NullOr(Schema.String),
  review_capability_missing: Schema.NullOr(MissingReviewCapabilitySchema),
})
export type ServerInfo = typeof ServerInfoSchema.Type

export const ModuleSummarySchema = Schema.Struct({
  name: Schema.String,
  module_class: Schema.String,
  enabled: Schema.Boolean,
  requires: Schema.Array(Schema.String),
  entity_type_count: Schema.Number,
  connection_type_count: Schema.Number,
})
export type ModuleSummary = typeof ModuleSummarySchema.Type

/** The envelope `GET /api/modules` answers with; the adapter hands callers the list inside it. */
export const ModuleSummaryListSchema = Schema.Struct({
  modules: Schema.Array(ModuleSummarySchema),
})

export const WriteHelpEntityTypeCatalogEntrySchema = Schema.Struct({
  prefix: Schema.String,
})
export type WriteHelpEntityTypeCatalogEntry =
  typeof WriteHelpEntityTypeCatalogEntrySchema.Type

/**
 * What this client reads of a connection type's catalogue entry: whether it has a direction. A
 * symmetric type has none, so a reading follows it both ways and shows its flow as a pulse.
 */
export const WriteHelpConnectionTypeCatalogEntrySchema = Schema.Struct({ symmetric: Schema.Boolean })

/**
 * Which entity types a `stakeholders` / `concerns` reference may name, per list — the ontology's
 * declaration. An empty list admits no reference; its entries are stated in words.
 */
export const PurposeLineEntityTypesSchema = Schema.Struct({
  stakeholders: Schema.Array(Schema.String),
  concerns: Schema.Array(Schema.String),
})
export type PurposeLineEntityTypes = typeof PurposeLineEntityTypesSchema.Type

/**
 * The slice of `/api/write-help` this client reads.
 *
 * The response declares eleven fields; four are used here, two of them for one fact each (`prefix`,
 * `symmetric`). A decoder narrower than its document is not drift — `Schema.Struct` ignores excess keys — but it
 * cannot be asserted with plain equality either, which is how it sat in `UNASSERTED_SCHEMAS` as
 * "not yet compared" and hid the one real divergence: `entity_type_catalog` is required in the
 * document and the server has no default for it, so the `optional` here was the client permitting
 * an absence the producer cannot express. The contract test asserts this against a named projection
 * of the document, so drift in the fields it *does* read still fails.
 */
export const WriteHelpSchema = Schema.Struct({
  entity_types_by_domain: Schema.Record({
    key: Schema.String,
    value: Schema.Array(Schema.String),
  }),
  entity_type_catalog: Schema.Record({
    key: Schema.String,
    value: WriteHelpEntityTypeCatalogEntrySchema,
  }),
  connection_type_catalog: Schema.Record({
    key: Schema.String,
    value: WriteHelpConnectionTypeCatalogEntrySchema,
  }),
  purpose_line_entity_types: PurposeLineEntityTypesSchema,
})
export type WriteHelp = typeof WriteHelpSchema.Type
