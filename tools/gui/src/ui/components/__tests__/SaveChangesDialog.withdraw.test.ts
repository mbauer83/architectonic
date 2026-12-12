// @vitest-environment jsdom
//
// Withdrawing the enterprise working branch takes back the promotions among its changes. The confirmation names
// them before anything is done, and the answer names each one taken back and anything it could not restore.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { Effect } from 'effect'
import type { EnterpriseWithdrawal } from '../../../domain'
import { modelServiceKey } from '../../keys'
import SaveChangesDialog from '../SaveChangesDialog.vue'

let app: App | null = null
let host: HTMLDivElement
const done: string[] = []

const promotion = { artifact_id: 'REQ@1.a.promoted', kind: 'entity', name: 'Promoted Requirement' }
const preview: EnterpriseWithdrawal = {
  ok: true, dry_run: true, discarded_branch: 'arch/work-1', promotions_to_take_back: [promotion],
  taken_back: [], not_taken_back: [],
}
const withdrawn: EnterpriseWithdrawal = {
  ok: true, dry_run: false, discarded_branch: 'arch/work-1', promotions_to_take_back: [promotion],
  taken_back: [{
    artifact_id: promotion.artifact_id, kind: 'entity', name: promotion.name, reference_id: 'GRF@1.b.ref',
    restored_to: 'model/x.md', origin: 'recorded', relations_restored: [], stand_ins_removed: [],
    not_restored: [], removed_from_enterprise_checkout: false,
  }],
  not_taken_back: [{ artifact_id: 'REQ@2.c.other', reason: 'its target is gone' }],
}

const settle = async () => {
  for (let i = 0; i < 4; i += 1) await nextTick()
  await new Promise((resolve) => setTimeout(resolve, 0))
}

const mount = async () => {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(SaveChangesDialog, {
    mode: 'enterprise-withdraw', syncStatus: null, onDone: (message: string) => done.push(message),
  }) })
  app.provide(modelServiceKey, {
    previewEnterpriseWithdrawal: () => Effect.succeed(preview),
    withdrawEnterpriseChanges: () => Effect.succeed(withdrawn),
  } as never)
  app.mount(host)
  await settle()
}

afterEach(() => { app?.unmount(); app = null; host.remove(); done.length = 0 })

describe('withdrawing the enterprise changes', () => {
  it('names the promotions it will take back before it is confirmed', async () => {
    await mount()

    const named = host.querySelector('[data-testid="withdraw-takes-back"]')
    expect(named?.textContent).toContain('Promoted Requirement')
    expect(named?.textContent).toContain('taken back into the engagement')
  })

  it('answers with each promotion taken back and each it could not restore', async () => {
    await mount()

    const confirm = [...host.querySelectorAll('button')].find((one) => one.textContent?.includes('Discard'))
    confirm?.click()
    await settle()

    expect(done).toHaveLength(1)
    expect(done[0]).toContain('taken back into the engagement: Promoted Requirement')
    expect(done[0]).toContain('not taken back: REQ@2.c.other: its target is gone')
  })
})
