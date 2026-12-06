import { Schema } from 'effect'

/**
 * References from assurance nodes out to architecture artifacts, as the store answers them: one as it was
 * registered, and the verification's report of those that no longer resolve.
 */

/** One reference; `resolved_at` is null until it has been checked against the repository. */
export const AssuranceArchRefRecordSchema = Schema.Struct({
  assurance_node_id: Schema.String,
  arch_artifact_id: Schema.String,
  ref_type: Schema.String,
  resolved_at: Schema.NullOr(Schema.String),
})
export type AssuranceArchRefRecord = typeof AssuranceArchRefRecordSchema.Type

/** A reference that resolves to a promoted element's proxy, with the enterprise element it stands for. */
export const AssuranceProxiedArchRefSchema = Schema.Struct({
  ...AssuranceArchRefRecordSchema.fields,
  enterprise_id: Schema.String,
})

/**
 * The references of the nodes the reader may see whose architecture artifact no longer exists
 * (`dangling_refs`), and those that name a proxy (`proxied_refs`). The same on every verification page.
 */
export const AssuranceArchitectureReferencesSchema = Schema.Struct({
  store: Schema.Literal('locked', 'unlocked'),
  checked: Schema.Number,
  dangling: Schema.Number,
  dangling_refs: Schema.Array(AssuranceArchRefRecordSchema),
  proxied: Schema.Number,
  proxied_refs: Schema.Array(AssuranceProxiedArchRefSchema),
})
export type AssuranceArchitectureReferences = typeof AssuranceArchitectureReferencesSchema.Type

/** What the verification says about references; null when no architecture model is loaded beside the store. */
export const AssuranceVerificationReferencesSchema = Schema.Struct({
  architecture_references: Schema.NullOr(AssuranceArchitectureReferencesSchema),
})

const AssuranceVerificationFindingSchema = Schema.Struct({
  code: Schema.String,
  message: Schema.String,
  node_id: Schema.NullOr(Schema.String),
  severity: Schema.String,
})

/** The reference as it was stored: the artifact id comes back canonicalised. */
export const AssuranceArchRefRegisteredSchema = Schema.Struct({
  assurance_node_id: Schema.String,
  arch_artifact_id: Schema.String,
  ref_type: Schema.String,
  status: Schema.Literal('registered'),
  verification_findings: Schema.optional(Schema.NullOr(Schema.Array(AssuranceVerificationFindingSchema))),
})
export type AssuranceArchRefRegistered = typeof AssuranceArchRefRegisteredSchema.Type
