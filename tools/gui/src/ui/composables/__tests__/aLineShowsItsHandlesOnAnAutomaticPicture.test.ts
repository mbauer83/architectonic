/**
 * A line selected on a picture still arranged automatically shows its handles at once. Its handles are read
 * from the routed line, and an automatic picture keeps PlantUML's lines unrouted until something takes it
 * over — so a selected arrow showed no anchors, bends or segments until some other change had been made.
 * Selecting a line now routes the picture as taking it over would, which keeps every line PlantUML drew
 * (`takeoverKeepsTheDrawnLines`), and takes nothing over: the picture stays automatic until a drag.
 */
import { Effect } from 'effect'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Extent, Point } from '../../../domain/layout/geometry'
import { LINE_DRAWING, SHAPE_DRAWING } from '../../../domain/layout/__tests__/canvasDrawingFixtures'
import type { LayoutGeometry } from '../../../domain/schemas/diagramLayoutGeometry'
import { pointsOf } from '../../../domain/schemas/diagramLayoutGeometry'
import { ref } from 'vue'
import { useArrangementSession } from '../useArrangementSession'
import { useLineGesture } from '../useLineGesture'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })

const element = (alias: string, extent: Extent) => ({
  alias, key: `APP@1.${alias}`, label: alias, extent, inside: undefined, words: [], outside_label: undefined,
  drawing: SHAPE_DRAWING,
})

const line = (index: number, source: string, target: string, course: [number, number][]) => ({
  index, key: `r${index}`, source, target, decorated: [false, true] as [boolean, boolean], course, label: '',
  label_size: undefined, drawing: LINE_DRAWING,
})

/** A, B and C in a row; A to B and B to C each drawn over the top, as PlantUML may. */
const geometry: LayoutGeometry = {
  artifact_id: 'ARC@1.a.test', name: 'Test', canvas: at(0, 0, 900, 400), backdrop: [],
  surround: { drawn: { left: 0, top: 0, right: 0, bottom: 0 }, parts: [] },
  elements: [element('A', at(20, 200, 120, 240)), element('B', at(320, 200, 420, 240)),
    element('C', at(620, 200, 720, 240))],
  boxes: [],
  relations: [
    line(0, 'A', 'B', [[70, 200], [70, 100], [370, 100], [370, 200]]),
    line(1, 'B', 'C', [[390, 200], [390, 60], [670, 60], [670, 200]]),
  ],
}

const drawn = (index: number): Point[] => pointsOf(geometry.relations[index].course)

beforeEach(() => {
  vi.stubGlobal('requestAnimationFrame', (frame: FrameRequestCallback) => { frame(0); return 1 })
  vi.stubGlobal('cancelAnimationFrame', () => undefined)
})
afterEach(() => vi.unstubAllGlobals())

describe('a line selected on a picture arranged automatically', () => {
  const opened = () => {
    const session = useArrangementSession(() => Effect.succeed([]))
    session.open(geometry)
    const gesture = useLineGesture(session, ref(null), ref(1), () => undefined)
    return { session, gesture }
  }

  it('has its routed course, and so its handles, without another change first', () => {
    const { session, gesture } = opened()
    expect(session.state.value?.byHand).toBe(false)
    gesture.select(0)
    expect(gesture.routed.value?.course).toEqual(drawn(0))
    expect(gesture.bends.value.length).toBeGreaterThan(0)
  })

  it('keeps every line where PlantUML drew it, and leaves the picture automatic', () => {
    const { session, gesture } = opened()
    gesture.select(1)
    expect(session.courses.value.get(0)).toEqual(drawn(0))
    expect(session.courses.value.get(1)).toEqual(drawn(1))
    expect(session.state.value?.byHand).toBe(false)
    expect(session.history.value).toEqual([])
  })
})
