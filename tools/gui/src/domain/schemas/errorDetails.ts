/**
 * Reading a refusal's details by what it is: whether it is worth retrying, and the details each code carries,
 * narrowed. The details union is not discriminated by `code` on the wire — the server keys details off the code,
 * but the envelope nests them — so each reader narrows by the code and the shape together, here, so that no
 * component re-derives the narrowing and gets it subtly wrong. The schemas are `errors`'.
 */
import type {
  ErrorBody,
  DrawnByHandDetailsSchema,
  GitCredentialsRequiredDetailsSchema,
  ReviewRefusalDetailsSchema,
  SpaceMemberPlacedDetailsSchema,
  ViewpointReferencedDetailsSchema,
} from './errors'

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
