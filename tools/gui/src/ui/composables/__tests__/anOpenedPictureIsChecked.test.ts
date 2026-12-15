/**
 * Check layout reads the picture as it was opened (owner, 2026-12-15): a picture still arranged automatically
 * keeps PlantUML's lines and has no routes of its own, and the check read nothing until the first change took
 * it over — so it reported no breach on opening, and after any change the breaches that were there from the start.
 */
import { Effect } from 'effect'
import { describe, expect, it } from 'vitest'
import type { Extent } from '../../../domain/layout/geometry'
import { LINE_DRAWING, SHAPE_DRAWING } from '../../../domain/layout/__tests__/canvasDrawingFixtures'
import type { LayoutGeometry } from '../../../domain/schemas/diagramLayoutGeometry'
import { useArrangementSession } from '../useArrangementSession'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })

const element = (alias: string, extent: Extent) => ({
  alias, key: `APP@1.${alias}`, label: alias, extent, inside: undefined, words: [], outside_label: undefined,
  drawing: SHAPE_DRAWING,
})

/** A, B and C in a row; PlantUML drew A to C straight through B. */
const geometry: LayoutGeometry = {
  artifact_id: 'ARC@1.a.test', name: 'Test', canvas: at(0, 0, 900, 400), backdrop: [],
  surround: { drawn: { left: 0, top: 0, right: 0, bottom: 0 }, parts: [] },
  elements: [element('A', at(20, 200, 120, 240)), element('B', at(320, 200, 420, 240)),
    element('C', at(620, 200, 720, 240))],
  boxes: [],
  relations: [{
    index: 0, key: 'r0', source: 'A', target: 'C', decorated: [false, true], course: [[120, 220], [620, 220]],
    label: '', label_size: undefined, drawing: LINE_DRAWING,
  }],
}

describe('an opened picture', () => {
  it('is checked as PlantUML drew it, before anything is touched', () => {
    const session = useArrangementSession(() => Effect.succeed([]))
    session.open(geometry)
    expect(session.state.value?.byHand).toBe(false)
    expect(session.breaches.value.map((one) => one.rule)).toContain('crosses-an-element')
  })

  it('reports the same breach after the picture is taken over', () => {
    const session = useArrangementSession(() => Effect.succeed([]))
    session.open(geometry)
    const opened = session.breaches.value.map((one) => one.rule)
    session.begin()
    expect(session.breaches.value.map((one) => one.rule)).toEqual(opened)
  })
})
