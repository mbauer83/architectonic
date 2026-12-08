// @vitest-environment jsdom
/**
 * A multi-selection's menu offers both removals (B201): taking the selection off this diagram, which asks
 * nothing, and deleting it from the model, which the editor asks about first.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, nextTick, type App } from 'vue'
import { Effect } from 'effect'
import type { DiagramEditing } from '../../composables/useDiagramEditing'
import { useArrangementSession } from '../../composables/useArrangementSession'
import CanvasSelectionMenu from '../CanvasSelectionMenu.vue'
import { DIAGRAM_WORDS } from '../canvasWords'
import { answered } from '../../composables/__tests__/permissionFixtures'
import type { Extent } from '../../../domain/layout/geometry'
import type { LayoutGeometry } from '../../../domain/schemas/diagramLayoutGeometry'
import { SHAPE_DRAWING } from '../../../domain/layout/__tests__/canvasDrawingFixtures'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })
const element = (alias: string, extent: Extent) => ({
  alias, key: `APP@1.${alias}`, label: alias, extent, inside: undefined, words: [], outside_label: undefined,
  drawing: SHAPE_DRAWING,
})
const geometry: LayoutGeometry = {
  artifact_id: 'ARC@1.a.test', name: 'Test', canvas: at(0, 0, 700, 500), backdrop: [],
  surround: { drawn: { left: 0, top: 0, right: 0, bottom: 0 }, parts: [] },
  elements: [element('A', at(20, 40, 120, 80)), element('B', at(400, 240, 500, 280))], boxes: [], relations: [],
}

let app: App | null = null
afterEach(() => { app?.unmount(); app = null; document.body.innerHTML = '' })

const mounted = async () => {
  const session = useArrangementSession(() => Effect.succeed([]))
  session.open(geometry)
  const editing = { session, remove: vi.fn() }
  const onDelete = vi.fn()
  const onDone = vi.fn()
  const host = document.createElement('div')
  document.body.appendChild(host)
  app = answered(createApp({ render: () => h(CanvasSelectionMenu, {
    editing: editing as unknown as DiagramEditing, selection: ['A', 'B'], words: DIAGRAM_WORDS, onDelete, onDone,
  }) }), [])
  app.mount(host)
  await nextTick()
  const item = (name: string) => [...host.querySelectorAll<HTMLButtonElement>('[role="menuitem"]')]
    .find((one) => one.textContent?.trim().startsWith(name))
  return { editing, onDelete, onDone, item }
}

describe('a selection\'s removals', () => {
  it('takes the selection off this diagram only', async () => {
    const { editing, onDelete, item } = await mounted()
    item('Remove from diagram')?.click()
    expect(editing.remove).toHaveBeenCalledWith(['A', 'B'])
    expect(onDelete).not.toHaveBeenCalled()
  })

  it('asks the editor to confirm a deletion from the model, and deletes nothing itself', async () => {
    const { editing, onDelete, item } = await mounted()
    const entry = item('Delete from model')
    expect(entry?.textContent).toContain(DIAGRAM_WORDS.deleteHint)
    entry?.click()
    expect(onDelete).toHaveBeenCalled()
    expect(editing.remove).not.toHaveBeenCalled()
  })
})
