// @vitest-environment jsdom
//
// Cleaning up broken references from the Proposed changes page: it asks what would be removed before it
// writes, names the references it keeps for a take-back, writes only on confirmation, and says why it is
// refused while the enterprise checkout is behind its remote.

import { afterEach, describe, expect, it } from 'vitest'
import { computed, createApp, h, nextTick, type App } from 'vue'
import { Effect } from 'effect'
import BrokenReferenceCleanup from '../BrokenReferenceCleanup.vue'
import { permissionsKey, reviewRepositoryKey } from '../../keys'
import { ALLOWED } from '../../../domain/permissions'
import type { BrokenReferenceCleanup as Cleanup } from '../../../domain/schemas/reviews'
import type { ReviewRepository } from '../../../ports/ReviewRepository'
import { NetworkError } from '../../../domain/errors'

const PLAN: Cleanup = {
  dry_run: true, executed: false, errors: [], enterprise_behind: 0,
  broken_grfs: ['GAR@1.a.gone'],
  actions: [
    { action: 'remove_connection', path: 'model/x.outgoing.md', detail: 'Remove archimate-serving from APP@2.b to GAR@1.a', artifact_id: null },
    { action: 'delete_grf', path: 'model/motivation/global-artifact-reference/GAR@1.a.gone.md', detail: 'Delete broken GRF GAR@1.a.gone', artifact_id: null },
  ],
  awaiting_take_back: [{ reference_id: 'GAR@3.c.kept', notice_id: 'n1', notice_shown: true, restore_from: 'review/x' }],
}

let app: App | null = null
let host: HTMLDivElement
const asked: boolean[] = []
let answer: () => Effect.Effect<Cleanup, NetworkError> = () => Effect.succeed(PLAN)

const repository = {
  cleanUpBrokenReferences: ({ dryRun }: { dryRun: boolean }) => {
    asked.push(dryRun)
    return answer().pipe(Effect.map((plan) => (dryRun ? plan : { ...plan, dry_run: false, executed: true })))
  },
} as unknown as ReviewRepository

const settle = async (): Promise<void> => { for (let i = 0; i < 4; i += 1) await nextTick() }
const click = async (root: HTMLElement, testid: string): Promise<void> => {
  root.querySelector<HTMLButtonElement>(`[data-testid="${testid}"]`)!.click()
  await settle()
}

const mounted = async (): Promise<HTMLElement> => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(BrokenReferenceCleanup) })
  app.provide(reviewRepositoryKey, repository)
  app.provide(permissionsKey, computed(() => () => ALLOWED))
  app.mount(host)
  await settle()
  return host
}

afterEach(() => { app?.unmount(); app = null; host.remove(); asked.length = 0; answer = () => Effect.succeed(PLAN) })

describe('cleaning up broken references', () => {
  it('asks first, names what would be removed and what is kept, and writes nothing', async () => {
    const shown = await mounted()

    await click(shown, 'cleanup-ask')

    expect(asked).toEqual([true])
    const said = shown.textContent ?? ''
    expect(said).toContain('Cleaning up would remove 1 broken reference')
    expect(said).toContain('Remove archimate-serving from APP@2.b to GAR@1.a')
    expect(said).toContain('Delete broken GRF GAR@1.a.gone')
    expect(said).toContain('GAR@3.c.kept is kept: its rejected promotion can still be taken back.')
  })

  it('writes on confirmation and says so', async () => {
    const shown = await mounted()

    await click(shown, 'cleanup-ask')
    await click(shown, 'cleanup-confirm')

    expect(asked).toEqual([true, false])
    expect(shown.textContent).toContain('Removed 1 broken reference')
    expect(shown.querySelector('[data-testid="cleanup-confirm"]')).toBeNull()
  })

  it('says there is nothing to remove and offers no confirmation', async () => {
    answer = () => Effect.succeed({ ...PLAN, broken_grfs: [], actions: [], awaiting_take_back: [] })
    const shown = await mounted()

    await click(shown, 'cleanup-ask')

    expect(shown.textContent).toContain('No broken references.')
    expect(shown.querySelector('[data-testid="cleanup-confirm"]')).toBeNull()
  })

  it('says why it is refused while the enterprise checkout is behind its remote', async () => {
    const refusal = 'The enterprise checkout is 1 commit behind its remote … Cleanup refuses: update the enterprise copy first.'
    answer = () => Effect.fail(new NetworkError({ status: 409, message: refusal }))
    const shown = await mounted()

    await click(shown, 'cleanup-ask')

    expect(shown.querySelector('[role="alert"]')?.textContent).toContain('update the enterprise copy first')
  })
})
