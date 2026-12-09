// What waits in the change workflow, as the header counts it: reviews with anything left to decide, for those
// who may review, and the rejections this engagement is still shown.

import { describe, expect, it } from 'vitest'
import { Effect } from 'effect'
import { attentionWords, changeAttention, readChangeAttention } from '../useChangeAttention'
import type { ReviewRepository } from '../../../ports/ReviewRepository'

const asked: string[] = []
const repository = (reviews: Effect.Effect<number, Error>, notices: Effect.Effect<number, Error>): ReviewRepository => ({
  countOpenReviews: () => { asked.push('reviews'); return reviews },
  countChangeNotices: () => { asked.push('notices'); return notices },
} as unknown as ReviewRepository)

const counts = () => [changeAttention.openReviews.value, changeAttention.rejections.value]

describe('what waits in the change workflow', () => {
  it('counts open reviews and rejections for someone who may review', async () => {
    await readChangeAttention(repository(Effect.succeed(2), Effect.succeed(1)), true)

    expect(counts()).toEqual([2, 1])
  })

  it('does not ask for reviews on behalf of someone who may not review', async () => {
    asked.length = 0

    await readChangeAttention(repository(Effect.succeed(2), Effect.succeed(3)), false)

    expect(asked).toEqual(['notices'])
    expect(counts()).toEqual([0, 3])
  })

  it('says nothing of a count it could not read', async () => {
    await readChangeAttention(repository(Effect.fail(new Error('409')), Effect.succeed(1)), true)

    expect(counts()).toEqual([0, 1])
  })

  it('says each count in words, and nothing where nothing waits', () => {
    expect(attentionWords(2, 1)).toEqual({ reviews: '2 open', notices: '1 rejection' })
    expect(attentionWords(0, 4)).toEqual({ reviews: '', notices: '4 rejections' })
  })
})
