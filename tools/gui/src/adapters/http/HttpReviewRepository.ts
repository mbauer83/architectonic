import {
  AcceptOutcomeSchema, BrokenReferenceCleanupSchema, ChangeNoticeListSchema, ChangeNoticeSchema, RejectOutcomeSchema,
  ReviewListSchema, ReviewSchema,
  TakeBackOutcomeSchema,
} from '../../domain/schemas/reviews'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import { Effect, Schema } from 'effect'
import type { ReviewRepository } from '../../ports/ReviewRepository'
import { buildUrl, deleteReq, fetchEveryPage, fetchJson, postJson } from './httpTransport'

/** The size of a collection, asked with its smallest page: every page states the whole collection's `total`. */
const totalOf = (path: string) =>
  fetchJson(buildUrl(path, { limit: 1 }), ReviewListSchema.pipe(Schema.pick('total'))).pipe(
    Effect.map((page) => page.total),
  )

/** The review surface, the notices of rejected work and the cleanup of references they bear on, over HTTP. */
export const makeHttpReviewRepository = (): ReviewRepository => ({
  listReviews: () => fetchEveryPage('/reviews', {}, ReviewListSchema),
  countOpenReviews: () => totalOf('/reviews'),
  readReview: (reviewId) => fetchJson(buildUrl(`/reviews/${encodeIdentitySegment(reviewId)}`), ReviewSchema),
  acceptChanges: (reviewId, changes, { note, dryRun, dropRelations = [] }) => postJson(
    buildUrl(`/reviews/${encodeIdentitySegment(reviewId)}/accept`),
    { changes, include_needed: false, note, dry_run: dryRun, drop_relations: dropRelations },
    AcceptOutcomeSchema,
  ),
  rejectChanges: (reviewId, remainder, reason) => postJson(
    buildUrl(`/reviews/${encodeIdentitySegment(reviewId)}/reject`), { remainder, reason }, RejectOutcomeSchema,
  ),
  listChangeNotices: () =>
    fetchEveryPage('/change-notices', { with_take_back_left: true }, ChangeNoticeListSchema),
  countChangeNotices: () => totalOf('/change-notices'),
  clearChangeNotice: (noticeId) =>
    deleteReq(buildUrl(`/change-notices/${encodeIdentitySegment(noticeId)}`), ChangeNoticeSchema),
  takeBackPromotions: (noticeId, { dryRun }) => postJson(
    buildUrl(`/change-notices/${encodeIdentitySegment(noticeId)}/take-back`), { dry_run: dryRun },
    TakeBackOutcomeSchema,
  ),
  cleanUpBrokenReferences: ({ dryRun }) => postJson(
    buildUrl('/connections/cleanup-broken-refs'), { dry_run: dryRun }, BrokenReferenceCleanupSchema,
  ),
})
