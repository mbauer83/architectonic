// @vitest-environment jsdom
//
// The notice an engagement is shown of a rejection of its work: who, when, the reason, the changes and the
// promotions it named, when it goes; and dismissing it, for the engagement.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { Effect } from 'effect'
import ChangeNotices from '../ChangeNotices.vue'
import { reviewRepositoryKey } from '../../keys'
import type { ChangeNotice } from '../../../domain/schemas/reviews'
import type { ReviewRepository } from '../../../ports/ReviewRepository'

const NOTICE: ChangeNotice = {
  notice_id: '20261208T112044Z-8c21', review_id: '20261208-091402', decided_by: 'r.hahn',
  decided_at: '2026-12-08T11:20:44.000Z', reason: 'The ledger is being remodelled.', expires_at: '2027-03-08T11:20:44Z',
  changes: [
    { kind: 'entity', artifact_id: 'APP@1.a', name: 'Settlement', rejected_as: 'change' },
    { kind: 'diagram', artifact_id: 'DIA@1.b', name: 'Card flow', rejected_as: 'promotion' },
  ],
}

let app: App | null = null
let host: HTMLDivElement
const cleared: string[] = []

const repository = {
  listChangeNotices: () => Effect.succeed({ items: [NOTICE], next_cursor: null, total: 1 }),
  clearChangeNotice: (id: string) => Effect.sync(() => { cleared.push(id); return NOTICE }),
} as unknown as ReviewRepository

const settle = async (): Promise<void> => { for (let i = 0; i < 4; i += 1) await nextTick() }

const mounted = async (): Promise<HTMLElement> => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(ChangeNotices) })
  app.provide(reviewRepositoryKey, repository)
  app.mount(host)
  await settle()
  return host
}

afterEach(() => { app?.unmount(); app = null; host.remove(); cleared.length = 0 })

describe('the notice of a rejection', () => {
  it('says who rejected what, why, and when the notice goes', async () => {
    const shown = (await mounted()).textContent ?? ''

    expect(shown).toContain('2 changes were rejected')
    expect(shown).toContain('r.hahn')
    expect(shown).toContain('The ledger is being remodelled.')
    expect(shown).toContain('Changes: Settlement')
    expect(shown).toContain('Promotions: Card flow')
    expect(shown).toContain('This notice goes on 2027-03-08.')
  })

  it('is dismissed for the engagement and leaves the page', async () => {
    const shown = await mounted()

    shown.querySelector<HTMLButtonElement>('.change-notice__dismiss')!.click()
    await settle()

    expect(cleared).toEqual([NOTICE.notice_id])
    expect(shown.querySelector('[data-testid="change-notice"]')).toBeNull()
  })
})
