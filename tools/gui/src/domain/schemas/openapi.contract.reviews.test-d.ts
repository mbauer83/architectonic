import { describe, expectTypeOf, it } from 'vitest'
import type { Immutable, SchemaType } from './contractOracle'
import type { components } from './openapi.generated'
import type {
  AcceptOutcomeSchema,
  ChangeNoticeListSchema,
  RejectOutcomeSchema,
  ReviewListSchema,
  ReviewSchema,
} from './reviews'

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

  it('decodes the notices of rejected work', () => {
    expectTypeOf<SchemaType<typeof ChangeNoticeListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ChangeNoticeListResponse']>
    >()
  })
})
