import type { Effect } from 'effect'
import type {
  AcceptOutcome, BrokenReferenceCleanup, ChangeChoice, ChangeNoticeList, ChangeNotice, RejectOutcome, Review,
  ReviewList, TakeBackOutcome,
} from '../domain/schemas/reviews'
import type { RepoError } from './repositoryErrors'

/**
 * The review of what engagements propose to the enterprise repository, and the proposing engagement's view of
 * its rejected work, with the cleanup of the references that work leaves pointing at nothing.
 *
 * Its own port: the reviewer's half is answered only on the deployment holding authority over the enterprise
 * repository, to its enterprise maintainers, and the proposer's half only where an engagement is served.
 */
export interface ReviewRepository {
  readonly listReviews: () => Effect.Effect<ReviewList, RepoError>
  /** How many reviews have anything left to decide: what the header says beside the Reviews entry. */
  readonly countOpenReviews: () => Effect.Effect<number, RepoError>
  readonly readReview: (reviewId: string) => Effect.Effect<Review, RepoError>
  /** Accept the chosen changes; `dryRun` answers what would be committed and changes nothing. */
  readonly acceptChanges: (
    reviewId: string, changes: readonly ChangeChoice[],
    options: { readonly note: string; readonly dryRun: boolean; readonly dropRelations?: readonly ChangeChoice[] },
  ) => Effect.Effect<AcceptOutcome, RepoError>
  /** Reject everything left open, as read, for a reason the proposing engagement is shown. */
  readonly rejectChanges: (
    reviewId: string, remainder: readonly ChangeChoice[], reason: string,
  ) => Effect.Effect<RejectOutcome, RepoError>
  /** The notices shown, and those dismissed or expired whose promotions can still be taken back (`shown`). */
  readonly listChangeNotices: () => Effect.Effect<ChangeNoticeList, RepoError>
  /** How many rejections this engagement is still shown. */
  readonly countChangeNotices: () => Effect.Effect<number, RepoError>
  /** Dismiss a notice for the engagement; answers it as it was. */
  readonly clearChangeNotice: (noticeId: string) => Effect.Effect<ChangeNotice, RepoError>
  /** Take the rejected promotions a notice names back into the engagement; `dryRun` answers what that would
   * do and changes nothing. */
  readonly takeBackPromotions: (
    noticeId: string, options: { readonly dryRun: boolean },
  ) => Effect.Effect<TakeBackOutcome, RepoError>
  /** Remove the engagement's references to what the enterprise no longer holds, and the relations naming
   * them; `dryRun` answers what would be removed and changes nothing. Refused while the enterprise checkout
   * is behind its remote. References a rejected promotion can still be taken back from are kept. */
  readonly cleanUpBrokenReferences: (
    options: { readonly dryRun: boolean },
  ) => Effect.Effect<BrokenReferenceCleanup, RepoError>
}
