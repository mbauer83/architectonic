import { Schema } from 'effect'

/**
 * The backend's error envelope, decoded.
 *
 * Every error response on the REST surface has this shape: `detail` is an object, not a sentence.
 * Decoding it is what lets a caller branch on `code` instead of matching on prose, and surface
 * `request_id` to a user who needs to report something.
 *
 * `details` is a closed union keyed by the code, mirroring the server's per-code DTOs. Decoding it
 * as an open object would have been less work and would have thrown away the reason it exists: a
 * caller that cannot narrow `details` is back to reading the message.
 *
 * The type-level contract assertions in `openapi.contract.test-d.ts` hold these against the
 * generated OpenAPI types, so a code added on the server without a decoder here is a type error.
 */

export const ERROR_CODES = [
  'bad_request',
  'forbidden',
  'not_found',
  'conflict',
  'validation_error',
  'write_rejected',
  'internal_error',
  'assurance_store_locked',
  'signal_mutation_denied',
  'invalid_vex_assessment',
  'analysis_method_mismatch',
  'analysis_not_empty',
  'entity_in_use',
  'provenance_immutable',
  'provenance_required',
  'invalid_participation',
  'node_legacy_invalid',
  // Shared with MCP so both surfaces use one refusal vocabulary. REST currently filters these
  // reads before responding, but the backend's closed ErrorCode union still publishes the member.
  'classification_ceiling_exceeded',
  // Assurance graph shape — each carries data the caller acts on differently.
  'duplicate_edge',
  'illegal_connection_type',
  'not_a_failure_mode',
  'traversal_time_budget_exceeded',
  'diagram_render_limit',
  'binding_cardinality_violation',
  'unknown_diagram_type',
  // Same reasoning, one surface over: the guidance catalogue is fixed, so an unknown topic names no
  // resource, and the reply is worth more as the topics that do exist than as prose.
  'unknown_guidance_topic',
  // A GSN diagram leaves the confidential store, so publishing one is refused when the argument's own
  // effective classification forbids it. It carries that classification: prose cannot be ranked.
  'classification_not_publishable',
  // The deployment lacks a capability: nothing the caller sends will fix it.
  'not_configured',
  'viewpoint_referenced',
  // A request body larger than its operation accepts; it carries the limit so the caller can send less.
  'request_too_large',
  // An answer larger than its operation's response budget, refused rather than sent; it carries the
  // budget, the size and the arguments that narrow the answer.
  'response_too_large',
  // Where accounts are served, a caller over a limit of the `limits:` settings: heavy operations per
  // principal, writes per token or session. 429 with `Retry-After`; its message says how long to wait.
  'rate_limited',
  // A git operation reaching the remote was refused for want of a credential. Names the protocol and
  // the remote so the GUI can ask for the right secret; never carries one.
  'git_credentials_required',
  // No usable credential: not logged in, a session that ended, a token that is unknown, expired or
  // revoked, or a refused login. One code for all of them; which it was is not the caller's to learn.
  'unauthenticated',
  // A write whose content carries a personal access token. Nothing was stored; the token is not echoed.
  'credential_in_content',
  // A space was to hold content groups another space holds; names each and the space holding it.
  'space_member_placed',
  // A write that would regenerate a picture drawn by hand; carries what the hand drew, which the editor
  // words the refusal from.
  'drawn_by_hand',
  // A decision on a review of the enterprise repository that was not made; names the changes it concerns.
  'review_moved', 'not_open', 'main_moved', 'needs_missing',
  'needs_rejected', 'does_not_verify', 'reason_required', 'remainder_mismatch',
] as const

export const ErrorCodeSchema = Schema.Literal(...ERROR_CODES)
export type ErrorCode = typeof ErrorCodeSchema.Type

export const FieldErrorSchema = Schema.Struct({
  field: Schema.String,
  message: Schema.String,
})

export const ValidationErrorDetailsSchema = Schema.Struct({
  field_errors: Schema.Array(FieldErrorSchema),
})

/** A denial the caller may or may not be able to retry. `retryable` is a decision, not a guess. */
export const DenialDetailsSchema = Schema.Struct({
  reason_code: Schema.String,
  // Required, not optional: the field has a server-side default, so it is *always* serialized.
  // Declaring it optional would let a caller treat "absent" as a fourth state that never occurs.
  retryable: Schema.Boolean,
})

export const MethodMismatchDetailsSchema = Schema.Struct({
  analysis_id: Schema.String,
  expected_method: Schema.String,
  actual_method: Schema.String,
})

export const AnalysisNotEmptyDetailsSchema = Schema.Struct({
  analysis_id: Schema.String,
  authored_node_count: Schema.Number,
})

export const EntityInUseDetailsSchema = Schema.Struct({
  node_id: Schema.String,
  referencing_analysis_ids: Schema.Array(Schema.String),
})

export const ProvenanceImmutableDetailsSchema = Schema.Struct({
  node_id: Schema.String,
  current_analysis_id: Schema.String,
})

export const InvalidParticipationDetailsSchema = Schema.Struct({
  node_id: Schema.String,
  analysis_id: Schema.String,
})

export const LegacyInvalidDetailsSchema = Schema.Struct({
  node_id: Schema.String,
  permitted_operation: Schema.String,
})

export const DuplicateEdgeDetailsSchema = Schema.Struct({
  edge_id: Schema.String,
  source_id: Schema.String,
  target_id: Schema.String,
  conn_type: Schema.String,
})

export const IllegalConnectionTypeDetailsSchema = Schema.Struct({
  source_type: Schema.String,
  target_type: Schema.String,
  conn_type: Schema.String,
  legal_types: Schema.Array(Schema.String),
})

export const NotAFailureModeDetailsSchema = Schema.Struct({
  node_id: Schema.String,
})

export const UnknownDiagramTypeDetailsSchema = Schema.Struct({
  diagram_type: Schema.String,
  analysis_id: Schema.String,
  method: Schema.String,
  available: Schema.Array(Schema.String),
})

export const UnknownGuidanceTopicDetailsSchema = Schema.Struct({
  topic: Schema.String,
  available_topics: Schema.Array(Schema.String),
})

/** The level of what the caller may see of the argument; null where only content outside their view forbids it. */
export const ClassificationNotPublishableDetailsSchema = Schema.Struct({
  effective_tlp: Schema.NullOr(Schema.String),
})

export const NotConfiguredDetailsSchema = Schema.Struct({
  capability: Schema.String,
  remedy: Schema.String,
})

export const ViewpointReferencerRefSchema = Schema.Struct({
  artifact_id: Schema.String,
  target_kind: Schema.Literal('diagram', 'matrix'),
})

export const ViewpointReferencedDetailsSchema = Schema.Struct({
  slug: Schema.String,
  referencers: Schema.Array(ViewpointReferencerRefSchema),
})

/** `diagram_render_limit`: how large the result was, and what the renderer will take. Both, because
 *  "too large" without them leaves the reader guessing how much to narrow by. */
export const DiagramRenderLimitDetailsSchema = Schema.Struct({
  entity_count: Schema.Number,
  max_entities: Schema.Number,
})

/** `binding_cardinality_violation`: which binding, what it declared, what it resolved to. The name
 *  is the actionable part — a query may declare several, and only one needs its criteria changed. */
export const BindingCardinalityDetailsSchema = Schema.Struct({
  binding: Schema.String,
  expected: Schema.String,
  found: Schema.Number,
})

/** `request_too_large`: the most the operation accepts, in bytes of request body. */
export const RequestTooLargeDetailsSchema = Schema.Struct({
  max_body_bytes: Schema.Number,
})

/** `response_too_large`: the operation's response budget, the answer's size, and the arguments that
 *  narrow it, in the order to try them. */
export const ResponseTooLargeDetailsSchema = Schema.Struct({
  budget_bytes: Schema.Number,
  response_bytes: Schema.Number,
  narrow_by: Schema.Array(Schema.String),
})

/** `rate_limited`: the limit the request met, and how many seconds to wait before asking again. */
export const RateLimitedDetailsSchema = Schema.Struct({
  limit: Schema.Literal(
    'heavy_in_flight',
    'heavy_per_minute',
    'writes_per_minute',
    'account_writes_per_minute',
    'address_sign_ins_per_minute',
    'sign_ins_per_minute',
  ),
  retry_after_seconds: Schema.Number,
})

/** `git_credentials_required`: which credential the remote asked for, and whether a held one was
 *  refused — what a prompt has to say when it asks again. `remote` has any userinfo removed. */
export const GitCredentialsRequiredDetailsSchema = Schema.Struct({
  protocol: Schema.Literal('ssh', 'https'),
  remote: Schema.String,
  rejected: Schema.Boolean,
})

/** `space_member_placed`: each content group asked for that another space holds already, and that space. */
export const SpaceMemberPlacedDetailsSchema = Schema.Struct({
  held: Schema.Array(Schema.Struct({
    engagement: Schema.String,
    kind: Schema.String,
    group: Schema.String,
    space: Schema.String,
  })),
})

/** A refused review decision: each change it concerns (kind and id null where none in particular), and what is said. */
export const ReviewRefusalDetailsSchema = Schema.Struct({
  concerns: Schema.Array(Schema.Struct({
    kind: Schema.NullOr(Schema.String),
    artifact_id: Schema.NullOr(Schema.String),
    said: Schema.String,
  })),
})

/** `drawn_by_hand`: the request field that gives the picture up (for a caller that states it; the editor
 * names none), whether the diagram is marked as drawn by hand, and otherwise what its picture draws that a
 * generated one would not, as the diagram read names it. */
export const DrawnByHandDetailsSchema = Schema.Struct({
  field: Schema.String,
  manual_layout: Schema.Boolean,
  hand_drawn: Schema.Struct({
    boxes: Schema.Array(Schema.String),
    elements: Schema.Array(Schema.String),
    relations: Schema.Array(Schema.Struct({
      source: Schema.String,
      target: Schema.String,
      type: Schema.optional(Schema.NullOr(Schema.String)),
    })),
    directions: Schema.Array(Schema.String),
  }),
})

export const ErrorDetailsSchema = Schema.Union(
  ValidationErrorDetailsSchema,
  DiagramRenderLimitDetailsSchema,
  BindingCardinalityDetailsSchema,
  DenialDetailsSchema,
  MethodMismatchDetailsSchema,
  AnalysisNotEmptyDetailsSchema,
  EntityInUseDetailsSchema,
  ProvenanceImmutableDetailsSchema,
  InvalidParticipationDetailsSchema,
  LegacyInvalidDetailsSchema,
  DuplicateEdgeDetailsSchema,
  IllegalConnectionTypeDetailsSchema,
  NotAFailureModeDetailsSchema,
  UnknownDiagramTypeDetailsSchema,
  UnknownGuidanceTopicDetailsSchema,
  ClassificationNotPublishableDetailsSchema,
  NotConfiguredDetailsSchema,
  ViewpointReferencedDetailsSchema,
  RequestTooLargeDetailsSchema,
  ResponseTooLargeDetailsSchema,
  RateLimitedDetailsSchema,
  GitCredentialsRequiredDetailsSchema,
  SpaceMemberPlacedDetailsSchema,
  DrawnByHandDetailsSchema,
  ReviewRefusalDetailsSchema,
)

export const ErrorBodySchema = Schema.Struct({
  code: ErrorCodeSchema,
  details: Schema.optional(Schema.NullOr(ErrorDetailsSchema)),
  message: Schema.String,
  request_id: Schema.String,
})

export const ErrorEnvelopeSchema = Schema.Struct({
  detail: ErrorBodySchema,
})

export type ErrorEnvelope = typeof ErrorEnvelopeSchema.Type
export type ErrorBody = typeof ErrorBodySchema.Type
export type ErrorDetails = typeof ErrorDetailsSchema.Type

/** Whether a failure is worth offering the user a retry for. */
export const isRetryable = (body: ErrorBody): boolean =>
  body.details != null && 'retryable' in body.details && body.details.retryable === true

export type ViewpointReferencedDetails = typeof ViewpointReferencedDetailsSchema.Type

/**
 * The referencers a `viewpoint_referenced` refusal carries, or null for any other failure.
 *
 * The union is not discriminated by `code` on the wire — the server keys details off the code, but
 * the envelope nests them — so narrowing needs both the code and a shape check. Doing it here means
 * no component re-derives the narrowing and gets it subtly wrong.
 */
export const viewpointReferencedDetails = (body: ErrorBody): ViewpointReferencedDetails | null =>
  body.code === 'viewpoint_referenced' && body.details != null && 'referencers' in body.details
    ? body.details
    : null

export type GitCredentialsRequiredDetails = typeof GitCredentialsRequiredDetailsSchema.Type

/** The credential a `git_credentials_required` refusal asks for, or null for any other failure.
 *  Narrowed by code and shape together, for the reason `viewpointReferencedDetails` gives. */
export const gitCredentialsRequiredDetails = (body: ErrorBody): GitCredentialsRequiredDetails | null =>
  body.code === 'git_credentials_required' && body.details != null && 'protocol' in body.details
    && 'rejected' in body.details
    ? body.details
    : null

export type SpaceMemberPlacedDetails = typeof SpaceMemberPlacedDetailsSchema.Type

/** Where the groups a `space_member_placed` refusal names are held, or null for any other failure.
 *  Narrowed by code and shape together, for the reason `viewpointReferencedDetails` gives. */
export const spaceMemberPlacedDetails = (body: ErrorBody): SpaceMemberPlacedDetails | null =>
  body.code === 'space_member_placed' && body.details != null && 'held' in body.details
    ? body.details
    : null

export type DrawnByHandDetails = typeof DrawnByHandDetailsSchema.Type

/** What the hand drew, for a `drawn_by_hand` refusal, or null for any other failure. Narrowed by code and
 *  shape together, for the reason `viewpointReferencedDetails` gives. */
export const drawnByHandDetails = (body: ErrorBody): DrawnByHandDetails | null =>
  body.code === 'drawn_by_hand' && body.details != null && 'hand_drawn' in body.details
    ? body.details
    : null

export type ReviewRefusalDetails = typeof ReviewRefusalDetailsSchema.Type

/** The changes a refused review decision names, or null for any other failure. Narrowed by shape, for the
 *  reason `viewpointReferencedDetails` gives. */
export const reviewRefusalDetails = (body: ErrorBody): ReviewRefusalDetails | null =>
  body.details != null && 'concerns' in body.details ? body.details : null
