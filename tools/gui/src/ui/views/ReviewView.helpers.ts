import type { OpenReviewSummary, Review, ReviewDecision, ReviewedChange } from '../../domain/schemas/reviews'
import type { ErrorCode } from '../../domain/schemas/errors'
import { type ReviewRefusalDetails, reviewRefusalDetails } from '../../domain/schemas/errorDetails'
import { counted } from '../../domain/countedNoun'
import { failureOf, readApiErrorBody } from '../lib/errors'

/** How a change is said on its row: its kind and what the branch does to it. */
export const kindLabel = (change: Pick<ReviewedChange, 'kind' | 'status'>): string =>
  `${change.kind === 'file' ? 'repository file' : change.kind} · ${change.status}`

/** Where a change stands, in words: never colour alone. */
export const STANDING_WORDS: Readonly<Record<ReviewedChange['standing'], string>> = {
  open: 'open',
  upstream: 'already on main',
  moved_upstream: 'main changed it after it was proposed',
  accepted: 'accepted',
  rejected: 'rejected',
}


/** "1 change", "3 changes": how every button and line on the review pages counts changes. */
export const changesCount = (count: number): string => counted(count, 'change')

/** A review's counts as the list and the page say them. */
export const countsLine = (review: Pick<OpenReviewSummary, 'counts'>): string => {
  const { open, moved_upstream: moved, accepted, rejected, upstream } = review.counts
  return [
    `${open} open`,
    moved ? `${moved} cannot be accepted` : '',
    accepted + upstream ? `${accepted + upstream} accepted` : '',
    rejected ? `${rejected} rejected` : '',
  ].filter(Boolean).join(' · ')
}

/** A kind in the singular and the plural, as a count of it is said. */
const kindWords = (kind: string): [string, string] => {
  if (kind === 'file') return ['repository file', 'repository files']
  return kind === 'entity' ? ['entity', 'entities'] : [kind, `${kind}s`]
}

/** How many changes of which kinds a review carries. */
export const kindsLine = (review: Pick<OpenReviewSummary, 'kinds'>): string => {
  const total = Object.values(review.kinds).reduce((sum, count) => sum + count, 0)
  const parts = Object.entries(review.kinds).map(([kind, count]) => counted(count, ...kindWords(kind)))
  return `${counted(total, 'change')}: ${parts.join(', ')}`
}

/** Who proposed a review and when, as its header and its row say it. */
export const originLine = (
  review: Pick<OpenReviewSummary, 'engagement' | 'submitted_by' | 'submitted_at' | 'branch'>,
): string =>
  [
    review.engagement || review.branch,
    review.submitted_by ? `submitted by ${review.submitted_by}` : '',
    review.submitted_at ? review.submitted_at.slice(0, 16).replace('T', ' ') : '',
  ].filter(Boolean).join(' · ')

/** One decision as the history above the list says it. */
export const decisionLine = (decision: ReviewDecision): string => {
  const when = decision.decided_at.slice(0, 16).replace('T', ' ')
  const what = decision.verdict === 'accept'
    ? `accepted ${decision.changes.length}`
    : `rejected ${decision.changes.length}: ${decision.reason ?? ''}`
  return `${when} · ${decision.decided_by} ${what}`
}

/** The decision that accepted or rejected `change`, where one did. */
export const decisionOf = (review: Review, change: ReviewedChange): ReviewDecision | undefined =>
  review.decisions.find((decision) => decision.changes.some((one) =>
    one.kind === change.kind && one.artifact_id === change.artifact_id && one.digest === change.digest))

/** One change a refused decision names, as the server's typed envelope carries it. */
export type ReviewConcern = ReviewRefusalDetails['concerns'][number]

/** A refused decision: its code (null where the failure was not a typed refusal), its words, the changes. */
export interface ReviewRefusal {
  readonly code: ErrorCode | null
  readonly message: string
  readonly concerns: readonly ReviewConcern[]
}

/**
 * What a refused decision said, read from the typed error envelope the review client fails with
 * (`reviewRefusalDetails`, the one reader of a review refusal's details); anything else is said as it came.
 */
export const refusalOf = (failure: unknown): ReviewRefusal => {
  const body = readApiErrorBody(failureOf(failure))
  if (body === null) {
    return { code: null, message: failure instanceof Error ? failure.message : String(failure), concerns: [] }
  }
  return { code: body.code, message: body.message, concerns: reviewRefusalDetails(body)?.concerns ?? [] }
}

/** A concern as the refusal lists it: the change by the name the review gives it, and its kind, where the
 *  review holds it; by its id otherwise. */
export const concernLine = (concern: ReviewConcern, changes: readonly ReviewedChange[] = []): string => {
  if (!concern.artifact_id) return concern.said
  const named = changes.find((one) => one.kind === concern.kind && one.artifact_id === concern.artifact_id)
  return named ? `${named.name} (${named.kind}): ${concern.said}` : `${concern.artifact_id}: ${concern.said}`
}
