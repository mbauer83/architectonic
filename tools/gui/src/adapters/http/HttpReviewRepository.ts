import {
  AcceptOutcomeSchema, ChangeNoticeListSchema, ChangeNoticeSchema, RejectOutcomeSchema, ReviewListSchema, ReviewSchema,
} from '../../domain/schemas/reviews'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import type { ReviewRepository } from '../../ports/ReviewRepository'
import { buildUrl, deleteReq, fetchEveryPage, fetchJson, postJson } from './httpTransport'

/** The review surface and the notices of rejected work, over HTTP. */
export const makeHttpReviewRepository = (): ReviewRepository => ({
  listReviews: () => fetchEveryPage('/reviews', {}, ReviewListSchema),
  readReview: (reviewId) => fetchJson(buildUrl(`/reviews/${encodeIdentitySegment(reviewId)}`), ReviewSchema),
  acceptChanges: (reviewId, changes, { note, dryRun }) => postJson(
    buildUrl(`/reviews/${encodeIdentitySegment(reviewId)}/accept`),
    { changes, include_needed: false, note, dry_run: dryRun },
    AcceptOutcomeSchema,
  ),
  rejectChanges: (reviewId, remainder, reason) => postJson(
    buildUrl(`/reviews/${encodeIdentitySegment(reviewId)}/reject`), { remainder, reason }, RejectOutcomeSchema,
  ),
  listChangeNotices: () => fetchEveryPage('/change-notices', {}, ChangeNoticeListSchema),
  clearChangeNotice: (noticeId) =>
    deleteReq(buildUrl(`/change-notices/${encodeIdentitySegment(noticeId)}`), ChangeNoticeSchema),
})
