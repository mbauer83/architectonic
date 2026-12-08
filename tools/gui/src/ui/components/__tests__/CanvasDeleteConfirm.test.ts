// @vitest-environment jsdom
//
// Deleting an element from the canvas names the relations that go with it (sketch 03·6, Q16): those
// from it are deleted with it, and one into it from another element keeps Save from deleting it. It names
// the other diagrams that draw it too, which keep Save from deleting it as well (B201), and a selection of
// several is asked about as one, in the order Save deletes them.

import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { Effect } from 'effect'
import CanvasDeleteConfirm from '../CanvasDeleteConfirm.vue'
import { modelServiceKey } from '../../keys'
import type { ModelService } from '../../../application/ModelService'
import type { ConnectionRecord } from '../../../domain/schemas/connections'
import { DIAGRAM_WORDS } from '../canvasWords'

const ID = 'BOB@1.abc.proposed-change'
const link = (source: string, sourceName: string, type: string, target: string, targetName: string): ConnectionRecord => ({
  artifact_id: `${source}---${target}@@${type}`, source, target, source_name: sourceName, target_name: targetName,
  conn_type: type, version: '1', status: 'active', content_text: '', specializations: [], metadata: {},
  associated_entities: [],
})

let app: App | null = null
let host: HTMLDivElement

const HERE = 'ARC@1.here.this-diagram'
const diagram = (artifact_id: string, name: string) => ({ artifact_id, name, diagram_type: 'archimate-layered', status: 'active' })

const mounted = async (
  connections: readonly ConnectionRecord[], drawnOn: readonly ReturnType<typeof diagram>[] = [],
  elements: readonly { id: string; name: string }[] = [{ id: ID, name: 'Proposed Change' }],
) => {
  const getConnections = vi.fn(() => Effect.succeed(connections))
  const getEntity = vi.fn(() => Effect.succeed({ referenced_in_diagrams: drawnOn }))
  const onConfirm = vi.fn()
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CanvasDeleteConfirm, {
    elements, diagramId: HERE, words: DIAGRAM_WORDS, onConfirm,
  }) })
  app.provide(modelServiceKey, { getConnections, getEntity } as unknown as ModelService)
  app.mount(host)
  await nextTick()
  await new Promise((resolve) => setTimeout(resolve, 0))
  await nextTick()
  return { getConnections, onConfirm }
}

afterEach(() => { app?.unmount(); app = null; host.remove() })

describe('the delete confirmation on the canvas', () => {
  it('lists the relations that go with the element, and those into it that would stop Save', async () => {
    const { getConnections } = await mounted([
      link(ID, 'Proposed Change', 'archimate-association', 'APP@1.x.repo', 'Repository'),
      link('PRC@1.y.review', 'Review', 'archimate-access', ID, 'Proposed Change'),
    ])
    expect(getConnections).toHaveBeenCalledWith(ID, 'any')
    const going = host.querySelector('[data-testid="delete-relations-going"]')
    expect(going?.textContent).toContain('Its relations go with it')
    expect(going?.nextElementSibling?.textContent).toContain('Proposed Change association Repository')
    const holding = host.querySelector('[data-testid="delete-relations-holding"]')
    expect(holding?.nextElementSibling?.textContent).toContain('Review access Proposed Change')
  })

  it('says when the element has no relations of its own, and names none that hold it', async () => {
    await mounted([])
    expect(host.querySelector('[data-testid="delete-relations-going"]')?.textContent)
      .toContain('no relations of its own')
    expect(host.querySelector('[data-testid="delete-relations-holding"]')).toBeNull()
  })

  it('names the other diagrams that draw it, and not this one', async () => {
    await mounted([], [diagram(HERE, 'This one'), diagram('ARC@2.other.overview', 'Overview')])
    const drawn = host.querySelector('[data-testid="delete-diagrams-holding"]')
    expect(drawn?.textContent).toContain('while other diagrams draw it')
    expect(drawn?.nextElementSibling?.textContent).toContain('Overview')
    expect(drawn?.nextElementSibling?.textContent).not.toContain('This one')
  })

  it('names no diagram where no other draws it', async () => {
    await mounted([], [diagram(HERE, 'This one')])
    expect(host.querySelector('[data-testid="delete-diagrams-holding"]')).toBeNull()
  })

  it('asks about several at once, deleting a source before what it relates to', async () => {
    const OTHER = 'APP@1.x.repo'
    const { onConfirm } = await mounted(
      [link(ID, 'Proposed Change', 'archimate-association', OTHER, 'Repository')], [],
      [{ id: OTHER, name: 'Repository' }, { id: ID, name: 'Proposed Change' }],
    )
    expect(host.querySelector('h3')?.textContent).toContain('these 2 elements')
    expect(host.querySelector('[data-testid="delete-relations-going"]')?.textContent).toContain('Their relations go with them')
    expect(host.querySelector('[data-testid="delete-relations-holding"]')).toBeNull()
    host.querySelector<HTMLButtonElement>('.cp-btn--danger')?.click()
    expect(onConfirm).toHaveBeenCalledWith([ID, OTHER])
  })
})
