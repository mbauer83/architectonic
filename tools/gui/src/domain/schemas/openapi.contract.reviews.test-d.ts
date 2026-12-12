import { describe, expectTypeOf, it } from 'vitest'
import type { Immutable, SchemaType } from './contractOracle'
import type { components } from './openapi.generated'
import type {
  AcceptOutcomeSchema,
  BrokenReferenceActionSchema,
  BrokenReferenceCleanupSchema,
  ChangeNoticeListSchema,
  RejectOutcomeSchema,
  ReviewListSchema,
  ReviewSchema,
  ReferenceAwaitingTakeBackSchema,
  ReviewedFieldSchema,
  StandingCountsSchema,
  StandingSchema,
  TakeBackOutcomeSchema,
  TakenBackPromotionSchema,
} from './reviews'
import type { EnterpriseWithdrawalSchema } from './sync-status'

/**
 * Type-level contract assertions for the review of the enterprise repository and the proposer's notices.
 *
 * The page selects on the needs these answers carry and sends back the digests it read, so a field the
 * decoder misses is one the selection or the decision silently drops.
 */
describe('the review of the enterprise repository', () => {
  it('decodes the list of open reviews', () => {
    expectTypeOf<SchemaType<typeof ReviewListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['OpenReviewListResponse']>
    >()
  })

  it('decodes one review with its changes, needs and decisions', () => {
    expectTypeOf<SchemaType<typeof ReviewSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ReviewResponse']>
    >()
  })

  it('decodes a field of a change, where a change stands, and the counts by standing', () => {
    expectTypeOf<SchemaType<typeof ReviewedFieldSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ReviewedField']>
    >()
    expectTypeOf<SchemaType<typeof StandingSchema>>().toEqualTypeOf<
      components['schemas']['ReviewedChange']['standing']
    >()
    expectTypeOf<SchemaType<typeof StandingCountsSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['StandingCounts']>
    >()
  })

  it('decodes what an accept did', () => {
    expectTypeOf<SchemaType<typeof AcceptOutcomeSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['AcceptChangesResponse']>
    >()
  })

  it('decodes what a rejection decided', () => {
    expectTypeOf<SchemaType<typeof RejectOutcomeSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['RejectChangesResponse']>
    >()
  })

  it('decodes what taking rejected promotions back did, and each promotion taken back', () => {
    expectTypeOf<SchemaType<typeof TakeBackOutcomeSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['TakeBackResponse']>
    >()
    expectTypeOf<SchemaType<typeof TakenBackPromotionSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['TakenBackPromotion']>
    >()
  })

  it('decodes a withdrawal and the promotions it takes back', () => {
    expectTypeOf<SchemaType<typeof EnterpriseWithdrawalSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['EnterpriseWithdrawResponse']>
    >()
  })

  it('decodes the notices of rejected work', () => {
    expectTypeOf<SchemaType<typeof ChangeNoticeListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ChangeNoticeListResponse']>
    >()
  })
})

describe('the cleanup of broken references', () => {
  // The panel lists what would be removed and what is kept for a take-back before it asks to remove anything,
  // so a field the decoder misses is one the reader confirms without seeing.
  it('decodes what a cleanup found and did', () => {
    expectTypeOf<SchemaType<typeof BrokenReferenceCleanupSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['BrokenReferenceCleanupResponse']>
    >()
    expectTypeOf<SchemaType<typeof BrokenReferenceActionSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['BrokenReferenceAction']>
    >()
    expectTypeOf<SchemaType<typeof ReferenceAwaitingTakeBackSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ReferenceAwaitingTakeBack']>
    >()
  })
})
