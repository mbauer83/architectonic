// @vitest-environment jsdom
//
// B201: deleting a relation from the model takes it out of every diagram that draws it, in the same write.
// The confirmation asks the deletion itself, as a dry run, which diagrams it would redraw and names them; a
// diagram laid out by hand refuses the deletion, and the refusal is shown with nothing to confirm.

import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, ref, type App } from 'vue'
import { Effect } from 'effect'
import { NetworkError } from '../../../domain/errors'
import type { ConnectionRemoval, ConnectionRowView } from '../../../domain'
import { modelServiceKey } from '../../keys'
import ConnectionRemoveModal from '../ConnectionRemoveModal.vue'

let app: App | null = null
let host: HTMLDivElement
const calls: string[] = []

const relation = {
  artifact_id: 'ACT@1.a---APP@2.b@@archimate-association', source: 'ACT@1.a', target: 'APP@2.b',
  conn_type: 'archimate-association',
} as ConnectionRowView

const preview = (redrawn: ConnectionRemoval['redrawn_diagrams']): ConnectionRemoval => ({
  wrote: false, path: 'p', artifact_id: relation.artifact_id, content: null, warnings: [], verification: null,
  redrawn_diagrams: redrawn,
})

const settle = async () => {
  for (let i = 0; i < 4; i += 1) await nextTick()
  await new Promise((resolve) => setTimeout(resolve, 0))
}

const mount = async (service: object, props: { enterprise?: boolean } = {}) => {
  host = document.createElement('div')
  document.body.appendChild(host)
  const modal = ref<{ requestRemove: (c: ConnectionRowView) => void } | null>(null)
  app = createApp({ render: () => h(ConnectionRemoveModal, { ref: modal, ...props }) })
  app.provide(modelServiceKey, {
    removeConnection: (id: string) => { calls.push(`remove ${id}`); return Effect.void },
    adminRemoveConnection: (id: string) => { calls.push(`admin remove ${id}`); return Effect.void },
    ...service,
  } as never)
  app.mount(host)
  modal.value?.requestRemove(relation)
  await settle()
}

const deleteButton = () => host.querySelector('.modal-btn--danger') as HTMLButtonElement

afterEach(() => { app?.unmount(); app = null; host.remove(); calls.length = 0 })

describe('deleting a relation from the model', () => {
  it('names the diagrams the deletion takes it out of', async () => {
    await mount({ previewRemoveConnection: () => Effect.succeed(preview([
      { artifact_id: 'CC@1.x.containers', name: 'Containers' },
      { artifact_id: 'ARC@2.y.layers', name: 'Layers' },
    ])) })

    const named = [...host.querySelectorAll('[data-testid="connection-remove-redrawn"] li')].map((li) => li.textContent?.trim())
    expect(named).toEqual(['Containers', 'Layers'])
    expect(host.textContent).not.toContain('dangling')
    expect(deleteButton().disabled).toBe(false)
  })

  it('deletes it when confirmed', async () => {
    await mount({ previewRemoveConnection: () => Effect.succeed(preview([])) })

    deleteButton().click()
    await settle()

    expect(calls).toEqual([`remove ${relation.artifact_id}`])
  })

  it('shows a hand-laid refusal and offers nothing to confirm', async () => {
    await mount({ previewRemoveConnection: () => Effect.fail(new NetworkError({
      status: 400, message: 'these diagrams keep drawing it through a re-sync: ARC@3.z.hand-laid',
    })) })

    expect(host.querySelector('[data-testid="connection-remove-refusal"]')?.textContent).toContain('ARC@3.z.hand-laid')
    expect(deleteButton().disabled).toBe(true)
  })
})

// B201, owner option (a): the enterprise relation is deleted as an engagement's is — the enterprise diagrams
// drawing it are redrawn without it, and an engagement diagram drawing it refuses the deletion. Old
// behaviour: the dialog listed the diagrams referring to it and warned they "will become dangling".
describe('deleting an enterprise relation from the model', () => {
  it('names the enterprise diagrams the deletion redraws, asked of the admin deletion itself', async () => {
    await mount({ previewAdminRemoveConnection: () => Effect.succeed(preview([
      { artifact_id: 'ARC@2.y.layers', name: 'Enterprise Layers' },
    ])) }, { enterprise: true })

    const named = [...host.querySelectorAll('[data-testid="connection-remove-redrawn"] li')].map((li) => li.textContent?.trim())
    expect(named).toEqual(['Enterprise Layers'])
    expect(host.textContent).not.toContain('dangling')

    deleteButton().click()
    await settle()
    expect(calls).toEqual([`admin remove ${relation.artifact_id}`])
  })

  it('shows the refusal naming an engagement diagram that draws it, with nothing to confirm', async () => {
    await mount({ previewAdminRemoveConnection: () => Effect.fail(new NetworkError({
      status: 400, message: 'diagrams of another repository draw it: ARC@3.z.engagement-view (Engagement View)',
    })) }, { enterprise: true })

    expect(host.querySelector('[data-testid="connection-remove-refusal"]')?.textContent).toContain('Engagement View')
    expect(deleteButton().disabled).toBe(true)
  })
})
