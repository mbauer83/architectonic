import type { OpenReviewSummary, Review, ReviewDecision, ReviewedChange } from '../../domain/schemas/reviews'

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

const plural = (count: number, one: string, many = `${one}s`): string => `${count} ${count === 1 ? one : many}`

/** "1 change", "3 changes": how every button and line on the review pages counts changes. */
export const changesCount = (count: number): string => plural(count, 'change')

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
  const parts = Object.entries(review.kinds).map(([kind, count]) => plural(count, ...kindWords(kind)))
  return `${plural(total, 'change')}: ${parts.join(', ')}`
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

/**
 * What a refused decision said, in its own words, and the changes it names. The server answers the refusal
 * in its error envelope; anything else is said as it came.
 */
export const refusalOf = (failure: unknown): { readonly message: string; readonly concerns: readonly string[] } => {
  const text = failure instanceof Error ? failure.message : String(failure)
  try {
    const body = JSON.parse(text.slice(text.indexOf('{'))) as {
      detail?: { message?: string; details?: { concerns?: readonly { artifact_id: string | null; said: string }[] } }
    }
    const detail = body.detail
    return {
      message: detail?.message ?? text,
      concerns: (detail?.details?.concerns ?? [])
        .map((one) => one.artifact_id ? `${one.artifact_id}: ${one.said}` : one.said),
    }
  } catch {
    return { message: text, concerns: [] }
  }
}
