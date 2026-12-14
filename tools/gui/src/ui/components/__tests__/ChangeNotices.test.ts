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
  notice_id: '20261208T112044Z-8c21', shown: true, take_back_left: true, review_id: '20261208-091402', decided_by: 'r.hahn',
  decided_at: '2026-12-08T11:20:44.000Z', reason: 'The ledger is being remodelled.', expires_at: '2027-03-08T11:20:44Z',
  changes: [
    { kind: 'entity', artifact_id: 'APP@1.a', name: 'Settlement', rejected_as: 'change' },
    { kind: 'diagram', artifact_id: 'DIA@1.b', name: 'Card flow', rejected_as: 'promotion' },
  ],
}

let app: App | null = null
let host: HTMLDivElement
const cleared: string[] = []

const taken = { notice_dismissed: true }
/** What the list answers: the notices, and whether a dismissed one still has promotions to take back. */
const listed: { items: readonly ChangeNotice[], takeBackLeft: boolean } = { items: [NOTICE], takeBackLeft: false }

const repository = {
  takeBackPromotions: (id: string, { dryRun }: { dryRun: boolean }) => Effect.succeed({
    notice_id: id, dry_run: dryRun, executed: !dryRun, verification_errors: [], skipped: [],
    notice_dismissed: taken.notice_dismissed,
    taken_back: [{
      artifact_id: 'DIA@1.b', kind: 'diagram', name: 'Card flow', reference_id: 'GAR@2.c',
      restored_to: 'diagram-catalog/diagrams/DIA@1.b.card-flow.puml', origin: 'recorded', relations_restored: [],
      stand_ins_removed: [], not_restored: [], removed_from_enterprise_checkout: true,
    }],
  }),
  listChangeNotices: () => Effect.sync(() => {
    const items = listed.items.map((one) => (cleared.includes(one.notice_id) ? { ...one, shown: false } : one))
    return { items: items.filter((one) => one.shown || listed.takeBackLeft), next_cursor: null, total: items.length }
  }),
  clearChangeNotice: (id: string) => Effect.sync(() => { cleared.push(id); return NOTICE }),
} as unknown as ReviewRepository

const settle = async (): Promise<void> => { for (let i = 0; i < 8; i += 1) await nextTick() }

const mounted = async (): Promise<HTMLElement> => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(ChangeNotices) })
  app.provide(reviewRepositoryKey, repository)
  app.mount(host)
  await settle()
  return host
}

afterEach(() => { app?.unmount(); app = null; host.remove(); cleared.length = 0; taken.notice_dismissed = true
  listed.items = [NOTICE]; listed.takeBackLeft = false
})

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

  it('says that dismissing it leaves its promotions to be taken back', async () => {
    const shown = await mounted()

    expect(shown.querySelector('[data-testid="change-notice-take-back-stays"]')?.textContent)
      .toContain('its promotions can still be taken back here')
  })

  it('stays listed once dismissed while its promotions can be taken back, with nothing left to dismiss', async () => {
    listed.takeBackLeft = true
    const shown = await mounted()

    shown.querySelector<HTMLButtonElement>('.change-notice__dismiss')!.click()
    await settle()

    expect(cleared).toEqual([NOTICE.notice_id])
    expect(shown.querySelector('[data-testid="change-notice"]')).not.toBeNull()
    expect(shown.textContent).toContain('dismissed or expired')
    expect(shown.textContent).toContain('This notice is no longer shown; its promotions can still be taken back.')
    expect(shown.querySelector('.change-notice__dismiss')).toBeNull()
    expect(shown.querySelector('[data-testid="take-back-ask"]')).not.toBeNull()
  })

  it('is dismissed for the engagement and leaves the page', async () => {
    const shown = await mounted()

    shown.querySelector<HTMLButtonElement>('.change-notice__dismiss')!.click()
    await settle()

    expect(cleared).toEqual([NOTICE.notice_id])
    expect(shown.querySelector('[data-testid="change-notice"]')).toBeNull()
  })

  const takeBack = async (shown: HTMLElement): Promise<void> => {
    for (const testid of ['take-back-ask', 'take-back-confirm']) {
      shown.querySelector<HTMLButtonElement>(`[data-testid="${testid}"]`)!.click()
      await settle()
    }
  }

  it('offers nothing to take back once its promotions were taken back, and says so', async () => {
    listed.items = [{ ...NOTICE, shown: false, take_back_left: false }]
    listed.takeBackLeft = true
    const shown = await mounted()

    expect(shown.querySelector('[data-testid="take-back-ask"]')).toBeNull()
    expect(shown.querySelector('[data-testid="change-notice-nothing-to-take-back"]')?.textContent)
      .toContain('Nothing on this notice is left to take back')
    expect(shown.textContent).not.toContain('its promotions can still be taken back')
  })

  it('offers no dismissal and names no expiry once a take-back has dismissed it', async () => {
    const shown = await mounted()

    await takeBack(shown)

    expect(shown.textContent).toContain('Nothing else is left on this notice, so it is dismissed.')
    expect(shown.querySelector('.change-notice__dismiss')).toBeNull()
    expect(shown.textContent).not.toContain('This notice goes on')
    expect(cleared).toEqual([])
  })

  it('stays to be dismissed where the take-back left something on it', async () => {
    taken.notice_dismissed = false
    const shown = await mounted()

    await takeBack(shown)

    expect(shown.querySelector('.change-notice__dismiss')).not.toBeNull()
    expect(shown.textContent).toContain('This notice goes on 2027-03-08.')
  })
})
