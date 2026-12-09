import { Schema } from 'effect'

/** One of a diagram's own boxes as a write that turns a box switch names it (`domain` is a layer box). */
export const NamedBoxSchema = Schema.Struct({
  label: Schema.String,
  kind: Schema.Literal('domain', 'type'),
  rule: Schema.optional(Schema.String),
  id: Schema.optional(Schema.String),
  'entity-ids': Schema.optional(Schema.Array(Schema.String)),
})
export type NamedBox = typeof NamedBoxSchema.Type
