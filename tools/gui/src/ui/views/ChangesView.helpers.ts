import type { ChangeSummary } from '../../domain/schemas/changes'
import {
  diagramDetailRoute,
  documentDetailRoute,
  entityDetailRoute,
} from '../router/artifactRoutes'

/**
 * Where a change's subject is opened: the promoted artifact itself, in its own kind's view.
 *
 * **Never the reference.** A global artifact reference is machinery — excluded from every list and
 * every search on purpose — and linking one put a page in front of readers that shows a proxy and a
 * description written for no one ("Engagement-repo proxy for promoted document …"). The artifact a
 * reader knows is the promoted one, which is what search returns and what they edited.
 */
export const changeSubjectRoute = (change: ChangeSummary): string => {
  switch (change.kind) {
    case 'document':
      return documentDetailRoute(change.target_id)
    case 'diagram':
      return diagramDetailRoute(change.target_id)
    case 'entity':
      return entityDetailRoute(change.target_id)
  }
}

/** What the change does, in the author's own terms rather than in file terms. */
export const changedFieldsLabel = (change: ChangeSummary): string => change.changed_fields.join(', ')

/**
 * The sentence explaining a standing that needs something done about it, or null when none does.
 *
 * `stale` and `conflicting` are the two where the author has to act, so neither is left to colour.
 */
export const conditionExplanation = (change: ChangeSummary): string | null => {
  switch (change.condition) {
    case 'current':
      return null
    case 'stale':
      return 'The enterprise artifact has moved since this was written.'
    case 'conflicting':
      return 'This change and the enterprise artifact disagree about the same content.'
  }
}

/**
 * What the state means for the author, which is not the same as what it is called.
 *
 * A draft has been put to nobody: taking it back costs nothing. A submitted change is under review,
 * so withdrawing it is visible to someone else — and saying so is the difference between an
 * informed click and a surprise.
 */
export const stateExplanation = (change: ChangeSummary): string => {
  switch (change.state) {
    case 'draft':
      return 'Not sent for review yet.'
    case 'submitted':
      return 'Under review. Taking it back withdraws it from whoever is looking.'
    case 'rejected':
      return rejectionLine(change)
  }
}

/** A rejected change's terminal record, as its row says it: who rejected it, when, and why. */
const rejectionLine = (change: ChangeSummary): string => {
  const rejection = change.rejection
  if (rejection === null) return 'Rejected.'
  return `Rejected by ${rejection.decided_by} on ${rejection.decided_at.slice(0, 10)}: ${rejection.reason}`
}

/** Whether a change is still live — something its author can take back, rebase or submit. A rejected one is a record. */
export const isLive = (change: ChangeSummary): boolean => change.state !== 'rejected'

/**
 * Whether a value is long enough that showing it whole would bury the row it belongs to.
 *
 * A field like `summary` covers the artifact's entire content section, so "what it says now" can be
 * several paragraphs — and a change replacing all of it with one line is exactly what an author
 * needs to see, at a size they can still scan. The threshold is a display decision, so it lives
 * here with the rest of them rather than in the template.
 */
export const isLongValue = (value: string | null): boolean => (value?.length ?? 0) > 240

/** The key that identifies one field of one change, for remembering which values are expanded. */
export const divergenceKey = (changeId: string, field: string): string => `${changeId}:${field}`

/**
 * Whether this change has a rebase worth offering.
 *
 * Only a stale one: a current change already sits on the artifact as it stands, so rebasing it would
 * do nothing and offering it would invite a reader to fix what is not broken. `conflicting` is
 * offered too — rehearsing is how a reader finds out *why*, and it writes nothing when it refuses.
 */
export const canBeRebased = (change: ChangeSummary): boolean => isLive(change) && change.condition !== 'current'

/** What a rebase concluded, in the words a reader acts on. */
export const rebaseOutcomeMessage = (outcome: string, reason: string): string => {
  switch (outcome) {
    case 'clean':
      return 'Brought onto the artifact as it stands.'
    case 'superseded':
      return `Already upstream — you can discard it. ${reason}`
    default:
      return `Still conflicting, and nothing was written. ${reason}`
  }
}

/**
 * The changes a submission would carry, in the order it would replay them.
 *
 * Drafts only: a change already submitted is on a branch somebody may be reading, and submitting it
 * again would open a second branch for the same work — rebasing is what puts it back in front of a
 * reviewer on the current head.
 *
 * The order is the page's, which is the order the reader is looking at. It has to come from
 * somewhere stated rather than from whichever set the client happened to build, because where two
 * changes touch one artifact the one replayed second decides the result.
 */
export const submittableIds = (changes: readonly ChangeSummary[]): readonly string[] =>
  changes.filter((change) => change.state === 'draft').map((change) => change.artifact_id)

/** What the submit control says, given how many changes it would carry. */
export const submitLabel = (count: number): string =>
  count === 1 ? 'Submit 1 change for review' : `Submit ${count} changes for review`
