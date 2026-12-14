// How the review pages say a review: its counts, its kinds, who proposed it, each decision, and a refusal in
// the server's own words.

import { describe, expect, it } from 'vitest'
import {
  changesCount, concernLine, countsLine, decisionLine, decisionOf, kindLabel, kindsLine, originLine, refusalOf,
} from '../ReviewView.helpers'
import type { Review, ReviewDecision, ReviewedChange } from '../../../domain/schemas/reviews'
import { Effect } from 'effect'
import { NetworkError } from '../../../domain'

const decision = (over: Partial<ReviewDecision>): ReviewDecision => ({
  decision_id: 'D1', verdict: 'accept', decided_by: 'r.hahn', decided_at: '2026-12-08T10:51:07.000Z', reason: null,
  commit: 'c93f12a0', changes: [{ kind: 'entity', artifact_id: 'A', name: 'Alpha', digest: 'd1' }], ...over,
})
const change = (over: Partial<ReviewedChange>): ReviewedChange => ({
  kind: 'entity', artifact_id: 'A', name: 'Alpha', status: 'added', standing: 'open', digest: 'd1', fields: [],
  needs: [], needed_by: [], moves_with: [], blocked_by: null, ...over,
})

describe('how a review is said', () => {
  it('counts changes in the singular and the plural', () => {
    expect([changesCount(1), changesCount(3)]).toEqual(['1 change', '3 changes'])
  })

  it('names only the standings that hold something, beside what is open', () => {
    const counts = { open: 2, moved_upstream: 1, accepted: 1, upstream: 1, rejected: 3 }

    expect(countsLine({ counts })).toBe('2 open · 1 cannot be accepted · 2 accepted · 3 rejected')
    const onlyOpen = { ...counts, moved_upstream: 0, accepted: 0, upstream: 0, rejected: 0 }
    expect(countsLine({ counts: onlyOpen })).toBe('2 open')
  })

  it('says how many changes of which kinds, a repository file by its name', () => {
    expect(kindsLine({ kinds: { entity: 2, file: 1, diagram: 2 } }))
      .toBe('5 changes: 2 entities, 1 repository file, 2 diagrams')
    expect(kindLabel({ kind: 'file', status: 'changed' })).toBe('repository file · changed')
    expect(kindLabel({ kind: 'relation', status: 'added' })).toBe('relation · added')
  })

  it('says who proposed a review, and falls back to its branch where no commit says', () => {
    const said = {
      engagement: 'ENG-PAYMENTS', submitted_by: 'm.keller', submitted_at: '2026-12-08T09:14:02+00:00', branch: 'b',
    }

    expect(originLine(said)).toBe('ENG-PAYMENTS · submitted by m.keller · 2026-12-08 09:14')
    const unsaid = { engagement: '', submitted_by: '', submitted_at: '', branch: 'arch/work-1' }
    expect(originLine(unsaid)).toBe('arch/work-1')
  })

  it('says a decision as the history does, a rejection with its reason', () => {
    expect(decisionLine(decision({}))).toBe('2026-12-08 10:51 · r.hahn accepted 1')
    expect(decisionLine(decision({ verdict: 'reject', reason: 'Not now.', commit: null })))
      .toBe('2026-12-08 10:51 · r.hahn rejected 1: Not now.')
  })

  it('finds the decision that named a change at the digest it has now', () => {
    const review = { decisions: [decision({})] } as unknown as Review

    expect(decisionOf(review, change({}))?.decision_id).toBe('D1')
    expect(decisionOf(review, change({ digest: 'revised' }))).toBeUndefined()
  })

  it('reads a refusal from the typed envelope the review client fails with: its code and the changes', async () => {
    const concerns = [
      { kind: 'relation', artifact_id: 'A---B@@archimate-aggregation', said: 'owned by Alpha, which is chosen' },
      { kind: null, artifact_id: null, said: 'main moved' },
    ]
    const envelope = { detail: {
      code: 'relation_split', message: 'Accepting an entity takes the relations it owns.', request_id: 'r1',
      details: { concerns },
    } }
    const failed = await Effect.runPromise(
      Effect.fail(new NetworkError({ status: 422, message: JSON.stringify(envelope) })),
    ).catch((failure: unknown) => failure)

    const refusal = refusalOf(failed)

    expect(refusal).toEqual({ code: 'relation_split', message: 'Accepting an entity takes the relations it owns.',
      concerns })
    expect(refusal.concerns.map((one) => concernLine(one)))
      .toEqual(['A---B@@archimate-aggregation: owned by Alpha, which is chosen', 'main moved'])
    const named = [{ kind: 'relation', artifact_id: 'A---B@@archimate-aggregation', name: 'Alpha → Beta' }]
    expect(concernLine(refusal.concerns[0], named as unknown as ReviewedChange[]))
      .toBe('Alpha → Beta (relation): owned by Alpha, which is chosen')
  })

  it('says anything that is not a typed refusal as it came', () => {
    expect(refusalOf(new Error('offline'))).toEqual({ code: null, message: 'offline', concerns: [] })
    expect(refusalOf('plain')).toEqual({ code: null, message: 'plain', concerns: [] })
  })
})
