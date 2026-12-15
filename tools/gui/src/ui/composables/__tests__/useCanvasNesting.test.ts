// @vitest-environment jsdom
/**
 * Dropping an element on another asks whether to make it part of that one (03·10); *Don't nest* puts it
 * back where the drag started, as one step Undo takes back, leaving the session as it was before the
 * drop. Opened from the menu instead, *Don't nest* only closes the question. A drop on a shape that
 * refuses it asks nothing and offers no list: one line says why (Q13). A nesting chosen is said in passing.
 */
import { describe, expect, it, vi } from 'vitest'
import { computed, effectScope, nextTick, ref } from 'vue'
import { Effect } from 'effect'
import type { Extent } from '../../../domain/layout/geometry'
import { moved } from '../../../domain/layout/canvasArrangement'
import { SHAPE_DRAWING } from '../../../domain/layout/__tests__/canvasDrawingFixtures'
import type { LayoutGeometry } from '../../../domain/schemas/diagramLayoutGeometry'
import { useArrangementSession } from '../useArrangementSession'
import type { CanvasPopoverLevel } from '../useCanvasPopover'
import { useCanvasNesting } from '../useCanvasNesting'
import type { DiagramEditing } from '../useDiagramEditing'
import type { DropVerdict } from '../../../domain/layout/dropVerdict'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })
const element = (alias: string, extent: Extent) => ({
  alias, key: `APP@1.${alias}`, label: alias, extent, inside: undefined, words: [], outside_label: undefined,
  drawing: SHAPE_DRAWING,
})
const geometry: LayoutGeometry = {
  artifact_id: 'ARC@1.a.test', name: 'Test', canvas: at(0, 0, 700, 500), backdrop: [],
  surround: { drawn: { left: 0, top: 0, right: 0, bottom: 0 }, parts: [] },
  elements: [element('A', at(20, 40, 120, 80)), element('B', at(400, 240, 500, 280))],
  boxes: [], relations: [],
}

const nesting = (verdict: DropVerdict | null = { kind: 'nest', words: 'Nest in B…' }, picture = geometry) => {
  const session = useArrangementSession(() => Effect.succeed([]))
  session.open(picture)
  const mode = ref<CanvasPopoverLevel | null>(null)
  const close = vi.fn(() => { mode.value = null })
  const drawRelation = vi.fn(() => Promise.resolve(true))
  const nest = vi.fn(() => Promise.resolve(true))
  const editing = { session, error: ref(null), drawRelation, nest } as unknown as DiagramEditing
  const members = computed(() => geometry.elements
    .map((one) => ({ alias: one.alias, id: one.key ?? one.alias, name: one.label })))
  const said: string[] = []
  const applied: unknown[] = []
  const source = ref('')
  const scope = effectScope()
  const used = scope.run(() => useCanvasNesting(
    editing, ref(null), source, members, { mode, error: ref(''), position: () => {}, close },
    (command) => { applied.push(command); return Promise.resolve(true) },
    { settled: () => Promise.resolve(verdict), say: (line) => said.push(line), nested: (part, whole) => `${part} in ${whole}` },
  ))!
  return { session, mode, close, used, said, applied, source, drawRelation, nest }
}

describe("Don't nest", () => {
  it('after a drop on an element, returns the element to where the drag started, as one undoable step', async () => {
    const { session, mode, used } = nesting()
    const started = session.state.value
    // The drag's own step: A dropped onto B.
    session.change((drawn, now) => moved(drawn, now, 'A', 390, 210))
    await used.dropped('A', 'B', 0, 0)
    expect(mode.value).toBe('nest')
    expect(used.asked.value).toBe('B')

    used.dontNest()
    await nextTick()
    expect(mode.value).toBeNull()
    expect(session.arrangement.value?.elements.get('A')).toEqual(started?.arrangement.elements.get('A'))
    expect(session.state.value?.byHand).toBe(started?.byHand)
    // Undo takes the return back: the element is where it was dropped again.
    session.undo()
    expect(session.arrangement.value?.elements.get('A')).toEqual(at(410, 250, 510, 290))
  })

  it('opened from the menu, only closes the question and changes nothing', () => {
    const { session, mode, close, used } = nesting()
    mode.value = 'nest'
    const before = session.state.value
    used.dontNest()
    expect(close).toHaveBeenCalledWith(true)
    expect(session.state.value).toBe(before)
    expect(session.history.value).toHaveLength(0)
  })
})

describe('a drop that is refused', () => {
  it('asks nothing and opens no list: one line says why, and the element stays where it was dropped', async () => {
    const { session, mode, used, said } = nesting({ kind: 'refused', why: 'B cannot hold A.' })
    session.change((drawn, now) => moved(drawn, now, 'A', 390, 210))
    await used.dropped('A', 'B', 0, 0)
    expect(mode.value).toBeNull()
    expect(used.asked.value).toBeNull()
    expect(said).toEqual(['B cannot hold A.'])
    expect(session.arrangement.value?.elements.get('A')).toEqual(at(410, 250, 510, 290))
  })

  it('says nothing where there is nothing to say', async () => {
    const { mode, used, said } = nesting(null)
    await used.dropped('A', 'B', 0, 0)
    expect(mode.value).toBeNull()
    expect(said).toEqual([])
  })
})

describe('a nesting chosen', () => {
  it('is kept as the containment relationship, and said to be a pending change', async () => {
    const { used, said, applied, source } = nesting()
    source.value = 'A'
    await used.nestUnder('B', 'archimate-composition')
    expect(applied).toEqual([expect.objectContaining({ op: 'model.relation.create' })])
    expect(said).toEqual(['A in B'])
  })
})

describe('a drop on an element that already holds it', () => {
  const RELATION = 'APP@1.B---APP@1.A@@archimate-composition'
  const box = (alias: string, extent: Extent): LayoutGeometry['boxes'][number] => ({
    alias, kind: 'authored-grouping', section: 'boxes', key: `g-${alias}`, label: alias, extent, inside: undefined,
    words: [], title_band: undefined, rule: undefined, holds_nothing: undefined, drawing: SHAPE_DRAWING,
  })
  // B in the diagram's own box Platform; A in another, Elsewhere, where its relation to B is drawn as a line.
  const boxed: LayoutGeometry = {
    ...geometry,
    elements: [{ ...element('A', at(20, 40, 120, 80)), inside: 'GRPA_2' }, { ...element('B', at(400, 240, 500, 280)),
      inside: 'GRPA_1' }],
    boxes: [box('GRPA_1', at(380, 200, 600, 320)), box('GRPA_2', at(0, 0, 200, 120))],
  }

  it('draws it as the part it is, in its whole\'s box: no question, no model change', async () => {
    const { mode, used, applied, drawRelation, nest } = nesting(
      { kind: 'part', words: 'Into B', holding: { relation: RELATION, drawn: true } }, boxed)
    await used.dropped('A', 'B', 0, 0)
    expect(mode.value).toBeNull()
    expect(used.asked.value).toBeNull()
    expect(applied).toEqual([])
    expect(drawRelation).not.toHaveBeenCalled()
    expect(nest).toHaveBeenCalledWith('A', 'GRPA_1')
  })

  it('draws a relation the model holds and the diagram does not draw', async () => {
    const { used, applied, drawRelation } = nesting({ kind: 'part', words: 'Into B', holding: { relation: RELATION,
      drawn: false } })
    await used.dropped('A', 'B', 0, 0)
    expect(drawRelation).toHaveBeenCalledWith(RELATION)
    expect(applied).toEqual([])
  })
})
