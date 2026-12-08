// @vitest-environment jsdom
/**
 * A selected line's menu (02·9, Q35): it opens on a right press over a line, or from the menu key or
 * Shift+F10 at the line's middle; Straighten drops the hand bends and keeps the ports, Move end to side
 * puts an end on the side chosen — each one step undo takes back.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick } from 'vue'
import type { App } from 'vue'
import { Effect } from 'effect'
import type { Extent } from '../../../domain/layout/geometry'
import { withRouteStated } from '../../../domain/layout/canvasRouteEdits'
import { LINE_DRAWING, SHAPE_DRAWING } from '../../../domain/layout/__tests__/canvasDrawingFixtures'
import type { LayoutGeometry } from '../../../domain/schemas/diagramLayoutGeometry'
import { useArrangementSession } from '../../composables/useArrangementSession'
import type { DiagramEditing } from '../../composables/useDiagramEditing'
import CanvasLineMenu from '../CanvasLineMenu.vue'
import { asksForTheMenu, isOnALine, selectedLineMiddle } from '../lineMenuPlace'
import { answered } from '../../composables/__tests__/permissionFixtures'
import { modelServiceKey } from '../../keys'
import type { ModelService } from '../../../application/ModelService'
import { DIAGRAM_WORDS } from '../canvasWords'
import { NetworkError } from '../../../domain/errors'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })
const element = (alias: string, extent: Extent) => ({
  alias, key: `APP@1.${alias}`, label: alias, extent, inside: undefined, words: [], outside_label: undefined,
  drawing: SHAPE_DRAWING,
})
const geometry: LayoutGeometry = {
  artifact_id: 'ARC@1.a.test', name: 'Test', canvas: at(0, 0, 700, 500), backdrop: [],
  surround: { drawn: { left: 0, top: 0, right: 0, bottom: 0 }, parts: [] },
  elements: [element('A', at(20, 40, 120, 80)), element('C', at(400, 240, 500, 280))],
  boxes: [],
  relations: [{
    index: 0, key: 'r', source: 'A', target: 'C', decorated: [false, true],
    course: [[120, 60], [400, 260]], label: '', label_size: undefined, drawing: LINE_DRAWING,
  }],
}

let app: App | null = null
beforeEach(() => {
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => { frame(0); return 1 })
  vi.stubGlobal('cancelAnimationFrame', () => undefined)
})
afterEach(() => {
  app?.unmount()
  app = null
  document.body.innerHTML = ''
  vi.unstubAllGlobals()
})

const mounted = async (refused: readonly string[] = []) => {
  const session = useArrangementSession(() => Effect.succeed([]))
  session.open(geometry)
  session.change((_drawn, now) => withRouteStated(now, 'r', {
    from: { side: 'right', at: 0.5 }, to: { side: 'left', at: 0.5 }, via: [[300, 60], [300, 260]],
  }))
  const done = vi.fn()
  const host = document.createElement('div')
  document.body.appendChild(host)
  app = answered(createApp({
    render: () => h(CanvasLineMenu, { editing: { session } as unknown as DiagramEditing, line: 0, onDone: done }),
  }), refused)
  app.mount(host)
  await nextTick()
  return { session, host, done }
}

const item = (host: HTMLElement, name: string) =>
  [...host.querySelectorAll<HTMLButtonElement>('[role="menuitem"]')].find((one) => one.textContent?.trim().startsWith(name))

describe('a line\'s menu', () => {
  it('straightens a line, keeping its ports, as one step', async () => {
    const { session, host, done } = await mounted()
    item(host, 'Straighten')?.click()
    expect(session.arrangement.value?.routes.get('r')).toEqual({ from: { side: 'right', at: 0.5 }, to: { side: 'left', at: 0.5 } })
    expect(done).toHaveBeenCalled()
    session.undo()
    expect(session.arrangement.value?.routes.get('r')?.via).toHaveLength(2)
  })

  it('moves an end onto the side chosen, saying which side it is on now', async () => {
    const { session, host } = await mounted()
    item(host, 'Move end to side')?.click()
    await nextTick()
    expect(host.querySelector('[data-end="to"][aria-current="true"]')?.getAttribute('data-side')).toBe('left')
    host.querySelector<HTMLButtonElement>('[data-end="to"][data-side="top"]')?.click()
    expect(session.arrangement.value?.routes.get('r')).toEqual({ from: { side: 'right', at: 0.5 }, to: { side: 'top', at: 0.5 } })
  })

  it('disables what the permission answer refuses, saying why, and does nothing when it is chosen (A-02.24)', async () => {
    const { session, host, done } = await mounted(['diagram.layout.route'])
    const straighten = item(host, 'Straighten')
    expect(straighten?.getAttribute('aria-disabled')).toBe('true')
    expect(straighten?.textContent).toContain('Not permitted for your role')
    expect(item(host, 'Edit relation')?.getAttribute('aria-disabled')).toBeNull()
    straighten?.click()
    expect(session.arrangement.value?.routes.get('r')?.via).toHaveLength(2)
    expect(done).not.toHaveBeenCalled()
  })
})

describe('where the menu opens', () => {
  it('on a line, its handles or its label, and from the menu key or Shift+F10', () => {
    const line = document.createElement('div')
    line.className = 'lab-line'
    const inner = document.createElement('span')
    line.appendChild(inner)
    expect(isOnALine(inner)).toBe(true)
    expect(isOnALine(document.body)).toBe(false)
    expect(asksForTheMenu(new KeyboardEvent('keydown', { key: 'ContextMenu' }))).toBe(true)
    expect(asksForTheMenu(new KeyboardEvent('keydown', { key: 'F10', shiftKey: true }))).toBe(true)
    expect(asksForTheMenu(new KeyboardEvent('keydown', { key: 'F10' }))).toBe(false)
    expect(selectedLineMiddle(document.body)).toBeNull()
  })
})

describe('a line removed from the diagram, or its relation deleted from the model (B201)', () => {
  const RELATION = { artifact_id: 'APP@1.A---APP@1.C@@archimate-serving', source_name: 'A', target_name: 'C',
    conn_type: 'archimate-serving' }
  const removal = (redrawn: readonly { artifact_id: string; name: string }[]) => ({
    wrote: false, path: 'p', artifact_id: RELATION.artifact_id, content: null, warnings: [], verification: null,
    redrawn_diagrams: redrawn,
  })

  const mountedWithWords = async (preview: ReturnType<typeof Effect.succeed> | ReturnType<typeof Effect.fail>) => {
    const session = useArrangementSession(() => Effect.succeed([]))
    session.open(geometry)
    const editing = {
      session, relationAt: vi.fn(() => RELATION), removeLine: vi.fn(() => Promise.resolve(true)),
      deleteRelation: vi.fn(() => Promise.resolve(true)), diagramId: () => 'ARC@1.a.test',
    }
    const done = vi.fn()
    const host = document.createElement('div')
    document.body.appendChild(host)
    app = answered(createApp({
      render: () => h(CanvasLineMenu, {
        editing: editing as unknown as DiagramEditing, line: 0, words: DIAGRAM_WORDS, onDone: done,
      }),
    }), [])
    app.provide(modelServiceKey, { previewRemoveConnection: () => preview } as unknown as ModelService)
    app.mount(host)
    await nextTick()
    return { editing, host, done }
  }
  const settled = async () => {
    await nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
    await nextTick()
  }

  it('removes the line from this diagram only', async () => {
    const { editing, host, done } = await mountedWithWords(Effect.succeed(removal([])))
    expect(item(host, 'Remove from diagram')?.textContent).toContain('it stays in the model')
    item(host, 'Remove from diagram')?.click()
    expect(editing.removeLine).toHaveBeenCalledWith(0)
    expect(editing.deleteRelation).not.toHaveBeenCalled()
    expect(done).toHaveBeenCalled()
  })

  it('asks before deleting from the model, naming the other diagrams that draw it, and not this one', async () => {
    const { editing, host } = await mountedWithWords(Effect.succeed(removal([
      { artifact_id: 'ARC@1.a.test', name: 'This one' }, { artifact_id: 'ARC@2.b.overview', name: 'Overview' },
    ])))
    item(host, 'Delete from model')?.click()
    await settled()
    const named = host.querySelector('[data-testid="line-delete-diagrams"]')
    expect(named?.nextElementSibling?.textContent).toContain('Overview')
    expect(named?.nextElementSibling?.textContent).not.toContain('This one')
    expect(editing.deleteRelation).not.toHaveBeenCalled()
    host.querySelector<HTMLButtonElement>('.cp-btn--danger')?.click()
    expect(editing.deleteRelation).toHaveBeenCalledWith(RELATION.artifact_id)
  })

  it('shows a refusal and offers nothing to confirm', async () => {
    const { editing, host } = await mountedWithWords(
      Effect.fail(new NetworkError({ status: 400, message: 'Cannot delete the relation: Hand laid keeps drawing it' })),
    )
    item(host, 'Delete from model')?.click()
    await settled()
    expect(host.querySelector('[data-testid="line-delete-refusal"]')?.textContent).toContain('Hand laid')
    const confirm = host.querySelector<HTMLButtonElement>('.cp-btn--danger')
    expect(confirm?.disabled).toBe(true)
    confirm?.click()
    expect(editing.deleteRelation).not.toHaveBeenCalled()
  })

  it('offers neither where the page does not delete from the model', async () => {
    const { host } = await mounted()
    expect(item(host, 'Remove from diagram')).toBeUndefined()
    expect(item(host, 'Delete from model')).toBeUndefined()
  })
})
