import { Schema } from 'effect'

/**
 * How the ontology regards a stored relationship between its two ends' types: held directly, or
 * derived from a chain of direct relationships. A relation the ontology classifies as neither — one a
 * diagram type owns, say — carries none.
 */
export const RelationshipStandingSchema = Schema.Literal('direct', 'derived')
export type RelationshipStanding = typeof RelationshipStandingSchema.Type

/**
 * One connection as the list read serves it, both endpoints resolved.
 *
 * The endpoint names, the association list, the specialization list and the metadata map are
 * *always* sent — the DTO fills each from the index or from a default — so none of them is optional
 * here. They were, and every reader carried a fallback for a case the server cannot produce.
 *
 * The three genuinely nullable fields are `optional(NullOr(…))` rather than `optional(…)`: this
 * shape is served permissively, so an unset multiplicity arrives as `null` and a decoder that
 * accepted only absence dropped the row.
 */
export const ConnectionRecordSchema = Schema.Struct({
  artifact_id: Schema.String,
  source: Schema.String,
  target: Schema.String,
  source_name: Schema.String,
  target_name: Schema.String,
  conn_type: Schema.String,
  version: Schema.String,
  status: Schema.String,
  content_text: Schema.String,
  src_multiplicity: Schema.optional(Schema.NullOr(Schema.String)),
  tgt_multiplicity: Schema.optional(Schema.NullOr(Schema.String)),
  specializations: Schema.Array(Schema.String),
  metadata: Schema.Record({ key: Schema.String, value: Schema.Unknown }),
  associated_entities: Schema.Array(Schema.String),
  /** Present only when the target was reached through a global-artifact reference: `target` is then
   *  the enterprise entity the reference stands for, and this is the reference itself. */
  gar_artifact_id: Schema.optional(Schema.NullOr(Schema.String)),
  relationship_standing: Schema.optional(Schema.NullOr(RelationshipStandingSchema)),
})
export type ConnectionRecord = typeof ConnectionRecordSchema.Type

export const ConnectionListSchema = Schema.Array(ConnectionRecordSchema)
export type ConnectionList = typeof ConnectionListSchema.Type

/**
 * The connections read, as the surface answers it: one page, `{items, next_cursor, total}`. The
 * adapter walks every page and unwraps the items, so callers still see the list.
 */
export const ConnectionListResponseSchema = Schema.Struct({
  items: ConnectionListSchema,
  next_cursor: Schema.NullOr(Schema.String),
  total: Schema.Number,
})

/**
 * One connection in an entity's context, both endpoints already resolved.
 *
 * Declared in its own right rather than by extending `ConnectionRecordSchema`, which was the
 * shorter spelling and the wrong shape. That schema describes the *list* read, where several fields
 * are genuinely optional and two more (`specializations`, `metadata`) exist that a context row never
 * carries — so extending it made six always-present fields optional and added two that cannot
 * arrive. The context read fills every field from a `NOT NULL` index column.
 */
export const EntityContextConnectionSchema = Schema.Struct({
  artifact_id: Schema.String,
  source: Schema.String,
  target: Schema.String,
  conn_type: Schema.String,
  version: Schema.String,
  status: Schema.String,
  path: Schema.String,
  content_text: Schema.String,
  associated_entities: Schema.Array(Schema.String),
  src_multiplicity: Schema.String,
  tgt_multiplicity: Schema.String,
  specializations: Schema.Array(Schema.String),
  source_name: Schema.String,
  target_name: Schema.String,
  source_artifact_type: Schema.String,
  target_artifact_type: Schema.String,
  source_domain: Schema.String,
  target_domain: Schema.String,
  source_scope: Schema.String,
  target_scope: Schema.String,
  /** Which end of the connection the entity being read is *not*. */
  other_entity_id: Schema.String,
  /** Which bucket this connection fell into. A closed vocabulary on the server, so it is one
   * here: a symmetric relation has no source-or-target answer, and a reader that treats the
   * value as free text has to reinvent that rule. */
  direction: Schema.Literal('outbound', 'inbound', 'symmetric'),
  relationship_standing: Schema.optional(Schema.NullOr(RelationshipStandingSchema)),
})
export type EntityContextConnection = typeof EntityContextConnectionSchema.Type

/**
 * What a connection surface needs of a connection, whichever read produced it.
 *
 * The list read and the entity-context read are genuinely different answers — the context row
 * resolves both endpoints and says which direction the connection ran, the list row carries a
 * metadata map and no direction — and the panels are handed whichever one the view holds. Naming the
 * shared subset lets both reads keep their own honest shape; the alternative was one of them
 * widening every field to optional so the other would fit, which is how the list row came to declare
 * six fields the server always sends as though it might not.
 *
 * `metadata` is optional here because a context row does not carry one. That is not a rounding of
 * the types: the connection edit form already reads it as `?? {}`, so an edit reached from the
 * context panel starts from an empty map.
 */
export type ConnectionRowView = {
  readonly artifact_id: string
  readonly source: string
  readonly target: string
  readonly conn_type: string
  readonly version: string
  readonly status: string
  readonly content_text: string
  readonly source_name: string
  readonly target_name: string
  readonly associated_entities: readonly string[]
  readonly specializations: readonly string[]
  readonly src_multiplicity?: string | null
  readonly tgt_multiplicity?: string | null
  readonly metadata?: Readonly<Record<string, unknown>>
  readonly relationship_standing?: RelationshipStanding | null
}

// ── Diagram preview result ────────────────────────────────────────────────────

/** One qualifier at a held relation's end: its name, and its type ("" where none is stated). */
export const EndQualifierSchema = Schema.Struct({ name: Schema.String, type: Schema.String })
export type EndQualifier = typeof EndQualifierSchema.Type

/**
 * What a held data-type relation states on its line beyond its label, roles and multiplicities, as the diagram
 * context read serves it: its note, `true` towards an end it is navigable to, and the qualifiers at each end.
 * Each is absent where the relation states none.
 */
export const dataTypeLineFields = {
  note: Schema.optional(Schema.String),
  src_navigable: Schema.optional(Schema.Boolean),
  tgt_navigable: Schema.optional(Schema.Boolean),
  src_qualifiers: Schema.optional(Schema.Array(EndQualifierSchema)),
  tgt_qualifiers: Schema.optional(Schema.Array(EndQualifierSchema)),
}

export const DiagramConnectionSchema = Schema.Struct({
  artifact_id: Schema.String,
  source: Schema.String,
  target: Schema.String,
  conn_type: Schema.String,
  version: Schema.String,
  status: Schema.String,
  content_text: Schema.String,
  source_name: Schema.String,
  target_name: Schema.String,
  source_alias: Schema.NullOr(Schema.String),
  target_alias: Schema.NullOr(Schema.String),
  edge_key: Schema.optional(Schema.NullOr(Schema.String)),
  edge_label_override: Schema.optional(Schema.NullOr(Schema.String)),
  // What a relation the diagram holds states on its line: its label, and the multiplicity and role at each end.
  label: Schema.optional(Schema.NullOr(Schema.String)),
  src_multiplicity: Schema.optional(Schema.NullOr(Schema.String)),
  tgt_multiplicity: Schema.optional(Schema.NullOr(Schema.String)),
  src_role: Schema.optional(Schema.NullOr(Schema.String)),
  tgt_role: Schema.optional(Schema.NullOr(Schema.String)),
  // A data-type relation states more: its note, where it is navigable (present only where it is), and the
  // qualifiers at each end.
  note: Schema.optional(Schema.NullOr(Schema.String)),
  src_navigable: Schema.optional(Schema.NullOr(Schema.Boolean)),
  tgt_navigable: Schema.optional(Schema.NullOr(Schema.Boolean)),
  src_qualifiers: Schema.optional(Schema.NullOr(Schema.Array(EndQualifierSchema))),
  tgt_qualifiers: Schema.optional(Schema.NullOr(Schema.Array(EndQualifierSchema))),
  // Set only for the ephemeral viewpoint-diagram viewer's derived connections (a real
  // persisted diagram's connections are always modeled, never composed) — `certainty`
  // non-null is what the sidebar uses to decide whether to offer the witness chain.
  certainty: Schema.optional(Schema.NullOr(Schema.Literal('certain', 'potential'))),
  hops: Schema.optional(Schema.NullOr(Schema.Number)),
  via_connection_ids: Schema.optional(Schema.Array(Schema.String)),
})
export type DiagramConnection = typeof DiagramConnectionSchema.Type
