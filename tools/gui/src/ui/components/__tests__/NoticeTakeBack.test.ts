// @vitest-environment jsdom
//
// The notice's button for a rejected promotion: it asks what taking back would do before it writes, names
// where each artifact would lie again and what cannot be restored, and writes only on confirmation.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { Effect } from 'effect'
import NoticeTakeBack from '../NoticeTakeBack.vue'
import { reviewRepositoryKey } from '../../keys'
import type { TakeBackOutcome } from '../../../domain/schemas/reviews'
import type { ReviewRepository } from '../../../ports/ReviewRepository'

const OUTCOME: TakeBackOutcome = {
  notice_id: 'n1', dry_run: true, executed: false, verification_errors: [], notice_dismissed: false,
  taken_back: [{
    artifact_id: 'REQ@1.a', kind: 'entity', name: 'Settle in a day', reference_id: 'GAR@2.b',
    restored_to: 'model/motivation/requirement/REQ@1.a.settle-in-a-day.md', origin: 'recorded',
    relations_restored: ['REQ@1.a---REQ@3.c@@archimate-influence'], stand_ins_removed: [],
    not_restored: [{ connection_id: 'REQ@1.a---REQ@4.d@@archimate-aggregation', reason: 'its target is gone' }],
    removed_from_enterprise_checkout: true,
  }],
  skipped: [{ artifact_id: 'DIA@5.e', reason: 'this engagement holds no reference to it' }],
}

let app: App | null = null
let host: HTMLDivElement
const asked: boolean[] = []
let answer: TakeBackOutcome = OUTCOME
let takenBack = 0
const dismissed: boolean[] = []

const repository = {
  takeBackPromotions: (_id: string, { dryRun }: { dryRun: boolean }) => Effect.sync(() => {
    asked.push(dryRun)
    return dryRun ? answer : { ...answer, dry_run: false, executed: true }
  }),
} as unknown as ReviewRepository

const settle = async (): Promise<void> => { for (let i = 0; i < 4; i += 1) await nextTick() }
const click = async (root: HTMLElement, testid: string): Promise<void> => {
  root.querySelector<HTMLButtonElement>(`[data-testid="${testid}"]`)!.click()
  await settle()
}

const mounted = async (): Promise<HTMLElement> => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(NoticeTakeBack, { noticeId: 'n1', onTakenBack: (gone: boolean) => { takenBack += 1; dismissed.push(gone) },
  }) })
  app.provide(reviewRepositoryKey, repository)
  app.mount(host)
  await settle()
  return host
}

afterEach(() => { app?.unmount(); app = null; host.remove(); asked.length = 0; answer = OUTCOME; takenBack = 0
  dismissed.length = 0 })

describe('taking a rejected promotion back from its notice', () => {
  it('asks first and says where each artifact would lie and what cannot be restored', async () => {
    const shown = await mounted()

    await click(shown, 'take-back-ask')

    expect(asked).toEqual([true])
    const said = shown.textContent ?? ''
    expect(said).toContain('Taking back would restore:')
    expect(said).toContain('Settle in a day')
    expect(said).toContain('model/motivation/requirement/REQ@1.a.settle-in-a-day.md')
    expect(said).toContain('1 relation restored')
    expect(said).toContain('its target is gone')
    expect(said).toContain('DIA@5.e stays as it is: this engagement holds no reference to it.')
    expect(takenBack).toBe(0)
  })

  it('says an artifact owned no relations, or that none came back, and never reads as a loss when none was', async () => {
    const [promotion] = OUTCOME.taken_back
    answer = { ...OUTCOME, taken_back: [{ ...promotion, relations_restored: [], not_restored: [] }] }
    const none = await mounted()
    await click(none, 'take-back-ask')
    expect(none.textContent).toContain('it owned no relations to restore')
    expect(none.textContent).not.toContain('0 relations')
    app?.unmount(); host.remove()

    answer = { ...OUTCOME, taken_back: [{ ...promotion, relations_restored: [] }] }
    const lost = await mounted()
    await click(lost, 'take-back-ask')
    expect(lost.textContent).toContain('no relation restored')
    expect(lost.textContent).toContain('its target is gone')
  })

  it('writes on confirmation and says so', async () => {
    const shown = await mounted()

    await click(shown, 'take-back-ask')
    await click(shown, 'take-back-confirm')

    expect(asked).toEqual([true, false])
    expect(shown.textContent).toContain('Taken back into this engagement:')
    expect(shown.querySelector('[data-testid="take-back-confirm"]')).toBeNull()
    expect(takenBack).toBe(1)
    expect(dismissed).toEqual([false])
    expect(shown.querySelector('[data-testid="take-back-dismisses"]')).toBeNull()
  })

  it('says that the notice goes with the act where nothing else is left on it', async () => {
    answer = { ...OUTCOME, skipped: [], notice_dismissed: true }
    const shown = await mounted()

    await click(shown, 'take-back-ask')
    expect(shown.textContent).toContain('Nothing else is left on this notice: taking back dismisses it.')
    await click(shown, 'take-back-confirm')

    expect(shown.textContent).toContain('Nothing else is left on this notice, so it is dismissed.')
    expect(dismissed).toEqual([true])
  })

  it('offers no confirmation where a finding would be introduced or nothing would come back', async () => {
    answer = { ...OUTCOME, verification_errors: ['E102: a relation names no entity'] }
    const shown = await mounted()

    await click(shown, 'take-back-ask')

    expect(shown.querySelector<HTMLButtonElement>('[data-testid="take-back-confirm"]')!.disabled).toBe(true)
    expect(shown.textContent).toContain('E102: a relation names no entity')
  })
})
