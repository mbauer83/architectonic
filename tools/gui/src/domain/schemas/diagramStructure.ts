/**
 * The structure one diagram type declares, as `GET /api/diagram-types/{type}/structure` serves it: the rules the
 * canvas evaluates what it offers from (plan §3.3). The server derives the wire shape from the domain's facet
 * values (`rest/contracts/diagram_structure.py`); this decoder is held to it by `openapi.contract.reads.test-d.ts`.
 */
import { Schema } from 'effect'

const Severity = Schema.Literal('refuse', 'warn')
const Bound = Schema.NullOr(Schema.Number)
const Pair = Schema.Tuple(Schema.String, Schema.String)

const Condition = Schema.Struct({
  field: Schema.String,
  holds: Schema.Literal('in', 'not-in'),
  values: Schema.Array(Schema.String),
})
const Subject = Schema.Union(
  Schema.Struct({ kind: Schema.String }),
  Schema.Struct({ connection: Schema.String }),
)

const EndBound = Schema.Struct({
  facet: Schema.Literal('end-bound'),
  kind: Schema.String,
  connection: Schema.String,
  direction: Schema.Literal('out', 'in'),
  ends: Schema.Array(Schema.String),
  minimum: Schema.Number,
  maximum: Bound,
  role: Schema.NullOr(Schema.Literal('placement', 'span')),
  when: Schema.NullOr(Condition),
  severity: Severity,
})
const PermittedEnd = Schema.Struct({
  facet: Schema.Literal('permitted-end'), connection: Schema.String, pairs: Schema.Array(Pair), severity: Severity,
})
const Parts = Schema.Struct({
  facet: Schema.Literal('parts'),
  kind: Schema.String,
  collection: Schema.String,
  admitted_when: Schema.NullOr(Condition),
  unique_by: Schema.NullOr(Schema.String),
  severity: Severity,
})
const KindCardinality = Schema.Struct({
  facet: Schema.Literal('kind-cardinality'), kind: Schema.String, minimum: Schema.Number, maximum: Bound,
})
const FieldCardinality = Schema.Struct({
  facet: Schema.Literal('field-cardinality'),
  kind: Schema.String,
  field: Schema.String,
  when: Schema.NullOr(Condition),
  minimum: Schema.Number,
  maximum: Bound,
  severity: Severity,
})
const RequiredField = Schema.Struct({
  facet: Schema.Literal('required-field'), kind: Schema.String, fields: Schema.Array(Schema.String), severity: Severity,
})
const Ordering = Schema.Struct({
  facet: Schema.Literal('ordering'),
  kind: Schema.String,
  axis: Schema.Literal('x', 'y', 'flow'),
  temporal: Schema.Boolean,
  collection: Schema.NullOr(Schema.String),
})
const Span = Schema.Struct({
  facet: Schema.Literal('span'),
  kind: Schema.String,
  operands: Schema.NullOr(Schema.String),
  start: Schema.String,
  end: Schema.String,
  over: Schema.String,
  nesting: Schema.Literal('nested-or-disjoint', 'disjoint'),
  severity: Severity,
})
const Reference = Schema.Struct({
  facet: Schema.Literal('reference'),
  kind: Schema.String,
  path: Schema.String,
  to: Schema.Array(Schema.String),
  to_connections: Schema.Array(Schema.String),
  to_own_part: Schema.NullOr(Schema.String),
  minimum: Schema.Number,
  maximum: Bound,
  exactly_one_when: Schema.NullOr(Condition),
  on_target_delete: Schema.Literal('remove-value', 'reanchor-previous', 'ask'),
  enforced_by: Schema.NullOr(Schema.String),
  severity: Severity,
})
const OccurrenceOrder = Schema.Struct({
  facet: Schema.Literal('occurrence-order'),
  kind: Schema.String,
  when: Condition,
  end: Schema.String,
  position: Schema.Literal('first', 'last'),
  once: Schema.Boolean,
  severity: Severity,
})
const PairedMarkers = Schema.Struct({
  facet: Schema.Literal('paired-markers'),
  kind: Schema.String,
  open_field: Schema.String,
  open_end: Schema.String,
  close_field: Schema.String,
  close_end: Schema.String,
  severity: Severity,
})
const Acyclic = Schema.Struct({ facet: Schema.Literal('acyclic'), connection: Schema.String, severity: Severity })
const KindCompatibility = Schema.Struct({
  facet: Schema.Literal('kind-compatibility'),
  connection: Schema.String,
  field: Schema.String,
  permits: Schema.Array(Pair),
  severity: Severity,
})
const ExclusiveTarget = Schema.Struct({
  facet: Schema.Literal('exclusive-target'), connection: Schema.String, severity: Severity,
})
const EndMultiplicity = Schema.Struct({
  facet: Schema.Literal('end-multiplicity'),
  connection: Schema.String,
  field: Schema.String,
  upper_at_most: Schema.Number,
  severity: Severity,
})
const ValueForm = Schema.Struct({
  facet: Schema.Literal('value-form'),
  subject: Subject,
  path: Schema.String,
  grammar: Schema.Literal('multiplicity'),
  severity: Severity,
})
const Unique = Schema.Struct({
  facet: Schema.Literal('unique'),
  kind: Schema.String,
  field: Schema.String,
  scope: Schema.Literal('diagram', 'workspace'),
  collection: Schema.NullOr(Schema.String),
  enforced_by: Schema.NullOr(Schema.String),
  severity: Severity,
})
const Entry = Schema.Struct({
  facet: Schema.Literal('entry'),
  over: Schema.Array(Schema.String),
  through: Schema.Array(Schema.String),
  severity: Severity,
})
const Undrawn = Schema.Struct({
  facet: Schema.Literal('undrawn'),
  subject: Subject,
  field: Schema.NullOr(Schema.String),
  values: Schema.Array(Schema.String),
  severity: Severity,
})
const ModuleRule = Schema.Struct({
  facet: Schema.Literal('module-rule'), code: Schema.String, severity: Schema.Literal('refuse', 'warn', 'advise'),
})

const Facet = Schema.Union(
  EndBound, PermittedEnd, Parts, KindCardinality, FieldCardinality, RequiredField, Ordering, Span, Reference,
  OccurrenceOrder, PairedMarkers, Acyclic, KindCompatibility, ExclusiveTarget, EndMultiplicity, ValueForm, Unique,
  Entry, Undrawn, ModuleRule,
)

const Arrangement = Schema.Union(
  Schema.Struct({ arrangement: Schema.Literal('free') }),
  Schema.Struct({
    arrangement: Schema.Literal('ordinal'), axes: Schema.Record({ key: Schema.String, value: Schema.String }),
  }),
  Schema.Struct({ arrangement: Schema.Literal('banded-flow'), band: Schema.String }),
)

const TargetDeletion = Schema.Union(
  Schema.Struct({ deletion: Schema.Literal('cascade') }),
  Schema.Struct({ deletion: Schema.Literal('detach') }),
  Schema.Struct({ deletion: Schema.Literal('refuse-while-connected') }),
  Schema.Struct({ deletion: Schema.Literal('bridge'), through: Schema.String }),
)

/**
 * One way a diagram of the type may be drawn differently: its values, each with its words, and its default.
 * `switch` where its two values are something drawn automatically (`on`) and the diagram's own (`off`): a form
 * draws it as a choice between the two states, under its values' labels, with `hint` beside it — turning it off
 * hands what is drawn over to the diagram and hides nothing. `computes` names the kind of box it has computed
 * while on.
 */
const RenderingOption = Schema.Struct({
  name: Schema.String,
  label: Schema.String,
  description: Schema.String,
  values: Schema.Array(Schema.Struct({ value: Schema.String, label: Schema.String })),
  default: Schema.String,
  switch: Schema.NullOr(Schema.Struct({
    on: Schema.String,
    off: Schema.String,
    hint: Schema.String,
    computes: Schema.NullOr(Schema.Literal('domain', 'type')),
  })),
})

export const DiagramStructureSchema = Schema.Struct({
  diagram_type: Schema.String,
  arrangement: Schema.NullOr(Arrangement),
  kinds: Schema.Array(Schema.String),
  connection_types: Schema.Array(Schema.String),
  facets: Schema.Array(Facet),
  on_target_delete: Schema.Record({ key: Schema.String, value: TargetDeletion }),
  on_delete: Schema.Record({ key: Schema.String, value: Schema.Literal('detach', 'refuse-while-holding') }),
  /** The ways a diagram of the type may be drawn differently; a diagram states its choice under `rendering-options`. */
  rendering_options: Schema.Array(RenderingOption),
})
export type DiagramStructure = typeof DiagramStructureSchema.Type
export type RenderingOption = DiagramStructure['rendering_options'][number]
export type StructureFacet = DiagramStructure['facets'][number]
export type StructureEndBound = Extract<StructureFacet, { readonly facet: 'end-bound' }>
export type StructureArrangement = NonNullable<DiagramStructure['arrangement']>
