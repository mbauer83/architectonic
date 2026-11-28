/**
 * Shaping a data-type picture's lines (DT-28): a label dragged stays on its line, the text at an end stays by its
 * end, a segment of the selected relation moves sideways — each one layout step stating the line's whole route, with
 * what its layout stated before kept.
 */
import { describe, expect, it } from 'vitest'
import type { PictureReading } from '../../../../domain/canvasPicture'
import type { DiagramDrawnLine } from '../../../../domain/schemas/diagramParts'
import type { CanvasGesture, GestureAt } from '../../../lib/structureCanvases'
import { REACH, linePressAt } from '../datatypeLines'
import { diagram, session } from './datatypeSession'

const reading: PictureReading = {
  places: [
    { node: 'dia', kind: 'classifier', box: { x: 100, y: 300, width: 100, height: 60 } },
    { node: 'art', kind: 'classifier', box: { x: 100, y: 100, width: 100, height: 80 } },
  ],
  points: [],
}
/** Diagram's generalization of Artifact: up from Diagram's top, across, up into Artifact's bottom. */
const line: DiagramDrawnLine = {
  key: 'g1',
  course: [{ x: 150, y: 300 }, { x: 150, y: 240 }, { x: 160, y: 240 }, { x: 160, y: 180 }],
  label: { left: 162, top: 250, right: 200, bottom: 262 },
  ends: [null, { left: 166, top: 184, right: 176, bottom: 196 }],
  decorated: [false, true],
  route: { via: [[150, 240], [160, 240]] },
}
const withLines = () => ({ ...session(diagram()), lines: [line] })

const over = (gesture: CanvasGesture | null, at: { x: number; y: number }): Extract<GestureAt, { says: string }> => {
  const meant = gesture?.over({ place: null, point: null }, at)
  if (!meant || !('says' in meant)) throw new Error(`not admitted: ${JSON.stringify(meant)}`)
  return meant
}
const routeOf = (meant: Extract<GestureAt, { says: string }>) =>
  ('commands' in meant.release && meant.release.layout?.kind === 'place' ? meant.release.layout.relations?.g1 : null)

describe('shaping a data-type line', () => {
  it('drags a label along its line, keeping the bends its layout states', () => {
    const meant = over(linePressAt({ x: 170, y: 256 }, reading, withLines(), []), { x: 172, y: 266 })

    expect(meant.says).toBe('Move the label')
    const route = routeOf(meant)
    expect(route?.via).toEqual([[150, 240], [160, 240]])
    expect(route?.label).toBeDefined()
  })

  it('keeps a label on its line however far it is dragged', () => {
    const route = routeOf(over(linePressAt({ x: 170, y: 256 }, reading, withLines(), []), { x: 900, y: 256 }))

    expect(Math.abs(route?.label?.dx ?? Infinity)).toBeLessThanOrEqual(REACH)
    expect(Math.abs(route?.label?.dy ?? Infinity)).toBeLessThanOrEqual(REACH)
  })

  it('drags the text at an end about that end, and no further than it reaches', () => {
    const drag = linePressAt({ x: 170, y: 190 }, reading, withLines(), [])

    expect(routeOf(over(drag, { x: 175, y: 188 }))?.to_text).toEqual({ dx: 5, dy: -2 })
    expect(routeOf(over(drag, { x: 470, y: 190 }))?.to_text).toEqual({ dx: REACH, dy: 0 })
  })

  it('moves a segment of the selected relation sideways, its decorated end’s run kept', () => {
    const drag = linePressAt({ x: 155, y: 240 }, reading, withLines(), ['g1'])
    const route = routeOf(over(drag, { x: 155, y: 220 }))

    expect(drag?.cursor).toBe('ns-resize')
    expect(route?.via).toEqual([[150, 220], [160, 220]])
    expect(route?.from).toEqual({ side: 'top', at: 0.5 })
  })

  it('leaves a press on a line that is not selected to select it', () => {
    expect(linePressAt({ x: 155, y: 240 }, reading, withLines(), [])).toBeNull()
  })
})
