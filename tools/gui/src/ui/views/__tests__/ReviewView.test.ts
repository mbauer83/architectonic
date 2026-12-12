// @vitest-environment jsdom
//
// The two review pages over a repository that answers from memory: the list with its rows and its empty and
// failed states, and one review with its header, its selection bar and the two decisions it opens.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App, type Component } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { Effect } from 'effect'
import ReviewView from '../ReviewView.vue'
import ReviewsView from '../ReviewsView.vue'
import { reviewRepositoryKey } from '../../keys'
import type { Review, ReviewedChange } from '../../../domain/schemas/reviews'
import type { ReviewRepository } from '../../../ports/ReviewRepository'
import { NetworkError } from '../../../domain'

const change = (name: string, over: Partial<ReviewedChange> = {}): ReviewedChange => ({
  kind: 'entity', artifact_id: name, name, status: 'added', standing: 'open', digest: `d-${name}`, fields: [],
  needs: [], needed_by: [], moves_with: [], blocked_by: null, ...over,
})
const review = (changes: readonly ReviewedChange[], decisions: Review['decisions'] = []): Review => ({
  review_id: 'R1', branch: 'arch/work-R1', tip: 't', engagement: 'ENG-PAYMENTS', submitted_by: 'm.keller',
  submitted_at: '2026-12-08T09:14:02+00:00', main: 'm', base: 'b', kinds: { entity: changes.length },
  counts: {
    open: changes.filter((one) => one.standing === 'open').length, moved_upstream: 0, upstream: 0,
    accepted: changes.filter((one) => one.standing === 'accepted').length,
    rejected: changes.filter((one) => one.standing === 'rejected').length,
  },
  changes, decisions,
})

let app: App | null = null
let host: HTMLElement = document.createElement('div')
afterEach(() => { app?.unmount(); app = null; host.remove() })

const settle = async (): Promise<void> => {
  for (let turn = 0; turn < 8; turn += 1) {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
  }
}

const mount = async (view: Component, repository: Partial<ReviewRepository>, at: string): Promise<HTMLElement> => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/reviews', component: ReviewsView }, { path: '/reviews/:reviewId', component: ReviewView }],
  })
  await router.push(at)
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(view) })
  app.use(router)
  app.provide(reviewRepositoryKey, repository as ReviewRepository)
  app.mount(host)
  await settle()
  return host
}
const button = (within: ParentNode, label: string): HTMLButtonElement =>
  [...within.querySelectorAll('button')].find((one) => one.textContent?.includes(label)) as HTMLButtonElement

describe('the list of reviews', () => {
  it('names each review by who proposed it, with its counts and a way in', async () => {
    const page = await mount(ReviewsView, {
      listReviews: () => Effect.succeed({
        items: [review([change('Alpha'), change('Beta')])], next_cursor: null, total: 1,
      }),
    }, '/reviews')

    const row = page.querySelector('[data-testid="review-row"]')
    expect(row?.textContent).toContain('ENG-PAYMENTS · submitted by m.keller')
    expect(row?.textContent).toContain('2 open')
    expect(row?.querySelector('a')?.getAttribute('href')).toBe('/reviews/R1')
  })

  it('says so where nothing waits, and says a failure in its own words', async () => {
    const empty = await mount(ReviewsView, {
      listReviews: () => Effect.succeed({ items: [], next_cursor: null, total: 0 }),
    }, '/reviews')
    expect(empty.querySelector('[data-testid="review-row"]')).toBeNull()
    app?.unmount()
    host.remove()

    const failed = await mount(ReviewsView, {
      listReviews: () => Effect.fail(new Error('This deployment reviews nothing.')) as never,
    }, '/reviews')
    expect(failed.textContent).toContain('This deployment reviews nothing.')
  })
})

describe('one review', () => {
  it('counts the selection, includes what a chosen change needs, and offers both decisions', async () => {
    const alpha = change('Alpha')
    const relation = change('Alpha to Beta', { kind: 'relation', needs: [{ kind: 'entity', artifact_id: 'Alpha' }] })
    const page = await mount(ReviewView, {
      readReview: () => Effect.succeed(review([alpha, relation])),
    }, '/reviews/R1')

    expect(page.querySelector('h1')?.textContent).toContain('ENG-PAYMENTS')
    expect(page.querySelector('[data-testid="review-counts"]')?.textContent).toContain('2 open')
    expect((page.querySelector('[data-testid="review-accept"]') as HTMLButtonElement).disabled).toBe(true)

    const boxes = [...page.querySelectorAll<HTMLInputElement>('[data-testid="review-change"] input[type="checkbox"]')]
    boxes[1]?.click()
    await settle()

    expect(page.textContent).toContain('2 selected (1 chosen, 1 needed by them)')
    expect(page.querySelector('[data-testid="review-accept"]')?.textContent).toContain('Accept 2 changes')
    expect(page.querySelector('[data-testid="review-reject"]')?.textContent).toContain('Reject the 2 open')

    boxes[0]?.click()
    await settle()
    expect(page.textContent).toContain('Also cleared: Alpha to Beta')
    button(page, 'Undo').click()
    await settle()
    expect(page.textContent).toContain('2 selected')
  })

  it('reads the review again after a rejection, and shows it decided with its history', async () => {
    const open = review([change('Alpha')])
    const decided = review([change('Alpha', { standing: 'rejected' })], [{
      decision_id: 'D1', verdict: 'reject', decided_by: 'r.hahn', decided_at: '2026-12-08T11:20:44.000Z',
      reason: 'Not now.', commit: null,
      changes: [{ kind: 'entity', artifact_id: 'Alpha', name: 'Alpha', digest: 'd-Alpha' }],
    }])
    const reasons: string[] = []
    let reads = 0
    const page = await mount(ReviewView, {
      readReview: () => Effect.sync(() => { reads += 1; return reasons.length > 0 ? decided : open }),
      rejectChanges: (_id, _remainder, reason) => Effect.sync(() => {
        reasons.push(reason)
        return { review_id: 'R1', decision_id: 'D1', closed: true, rejected: [
          { kind: 'entity' as const, artifact_id: 'Alpha', name: 'Alpha', status: 'added', included: false },
        ] }
      }),
    }, '/reviews/R1')

    ;(page.querySelector('[data-testid="review-reject"]') as HTMLButtonElement).click()
    await settle()
    const reason = document.querySelector<HTMLTextAreaElement>('[data-testid="reject-reason"]')!
    reason.value = 'Not now.'
    reason.dispatchEvent(new Event('input'))
    await settle()
    button(document, 'Reject 1 change').click()
    await settle()

    expect(reasons).toEqual(['Not now.'])
    expect(reads).toBe(2)
    expect(page.querySelector('[data-testid="review-counts"]')?.textContent).toContain('0 open · 1 rejected')
    expect(page.querySelector('[data-testid="review-history"]')?.textContent).toContain('r.hahn rejected 1: Not now.')
    expect(page.querySelector('[data-testid="review-status"]')?.textContent).toContain('1 change rejected.')
    expect(page.textContent).toContain('Every change in this set has been decided.')
    expect(page.querySelector('[data-testid="review-reject"]')).toBeNull()
  })

  it('offers the three ways on when accepting an entity would leave a relation it owns behind', async () => {
    const owner = change('Alpha')
    const relation = change('Alpha to Beta', {
      kind: 'relation', artifact_id: 'Alpha---Beta@@archimate-aggregation',
      needs: [{ kind: 'entity', artifact_id: 'Alpha' }, { kind: 'entity', artifact_id: 'Beta' }],
    })
    const asked: Array<readonly string[]> = []
    const summary = (one: ReviewedChange) => ({
      kind: one.kind, artifact_id: one.artifact_id, name: one.name, status: one.status, included: false,
    })
    const split = { detail: {
      code: 'relation_split', message: 'Accepting an entity takes the relations it owns.', request_id: 'r1',
      details: { concerns: [{ kind: 'relation', artifact_id: relation.artifact_id, said: 'owned by Alpha' }] },
    } }
    const page = await mount(ReviewView, {
      readReview: () => Effect.succeed(review([owner, relation, change('Beta')])),
      acceptChanges: (_id, _changes, { dryRun, dropRelations = [] }) => {
        asked.push(dropRelations.map((one) => one.artifact_id))
        return dropRelations.length === 0
          ? Effect.fail(new NetworkError({ status: 422, message: JSON.stringify(split) }))
          : Effect.succeed({ review_id: 'R1', dry_run: dryRun, main: 'm', commit: null, decision_id: null,
            closed: false, accepted: [summary(owner)], dropped: [summary(relation)], dropped_decision_id: null })
      },
    }, '/reviews/R1')

    page.querySelector<HTMLInputElement>('[data-testid="review-change"] input[type="checkbox"]')?.click()
    await settle()
    ;(page.querySelector('[data-testid="review-accept"]') as HTMLButtonElement).click()
    await settle()

    const choices = document.querySelector('[data-testid="accept-relation-split"]')
    expect(document.querySelector('[role="alert"]')?.textContent).toContain('owned by Alpha')
    expect(choices?.textContent).toContain('Accept the relations too')
    expect(choices?.textContent).toContain('Leave both for the rejection')
    button(choices!, 'Drop the relations').click()
    await settle()

    expect(asked.at(-1)).toEqual([relation.artifact_id])
    expect(document.querySelector('[data-testid="accept-dropped"]')?.textContent).toContain('Alpha to Beta')
  })

  it('says why a review could not be read', async () => {
    const page = await mount(ReviewView, {
      readReview: () => Effect.fail(new Error('No review is called \'R1\'.')) as never,
    }, '/reviews/R1')

    expect(page.querySelector('[role="alert"]')?.textContent).toContain('No review is called')
  })
})
