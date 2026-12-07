/**
 * Dragging on a data-type picture with free layout (DT-28, DT-20): a press inside a card moves it — one step that
 * places it where it is dropped, the outline following the pointer — and dropped inside a package's box it also
 * joins it, dropped outside its package it leaves; a package carries what it holds. A press on a card's edge still
 * draws a relation. The arrows move a card one grid step.
 */
import { describe, expect, it } from 'vitest'
import type { PictureReading } from '../../../../domain/canvasPicture'
import type { CanvasGesture, CanvasWhere, GestureAt } from '../../../lib/structureCanvases'
import { GRID, datatypeNudge, datatypePressAt } from '../datatypeGestures'
import { diagram, session } from './datatypeSession'

const reading: PictureReading = {
  places: [
    { node: 'art', kind: 'classifier', box: { x: 100, y: 100, width: 120, height: 80 } },
    { node: 'dia', kind: 'classifier', box: { x: 100, y: 300, width: 120, height: 60 } },
    { node: 'pk', kind: 'package', box: { x: 400, y: 100, width: 200, height: 200 } },
  ],
  points: [],
}
const placeOf = (node: string): CanvasWhere =>
  ({ place: reading.places.find((one) => one.node === node) ?? null, point: null })

const released = (gesture: CanvasGesture | null, at: { x: number; y: number }): Extract<GestureAt, { says: string }> => {
  const meant = gesture?.over({ place: null, point: null }, at)
  if (!meant || !('says' in meant)) throw new Error(`not admitted: ${JSON.stringify(meant)}`)
  return meant
}

describe('moving a card on a data-type picture', () => {
  it('places the card by the pointer’s travel, as one step with no commands', () => {
    const now = session(diagram())
    const drag = datatypePressAt(placeOf('art'), { x: 150, y: 140 }, reading, now)

    const meant = released(drag, { x: 180, y: 150 })

    expect(meant.says).toBe('Move Artifact')
    expect(meant.release).toEqual({ commands: [], layout: { kind: 'place', elements: { art: { x: 130, y: 110 } } } })
    expect(meant.marks).toContainEqual({ box: { x: 130, y: 110, width: 120, height: 80 }, tone: 'carried' })
  })

  it('joins the package it is dropped in, in the same step as the move', () => {
    const now = session(diagram())
    const meant = released(datatypePressAt(placeOf('art'), { x: 150, y: 140 }, reading, now), { x: 450, y: 150 })

    expect(meant.says).toBe('Into Folder')
    expect('commands' in meant.release && meant.release.commands).toEqual([
      { op: 'diagram.part.connect', link: 'dt-package-member-1', connection: 'dt-package-member', source: 'art',
        target: 'pk' }])
    expect('commands' in meant.release && meant.release.layout).toEqual(
      { kind: 'place', elements: { art: { x: 400, y: 110 } } })
  })

  it('leaves its package when dropped outside it', () => {
    const now = session(diagram({}, [{ id: 'm1', conn_type: 'dt-package-member', source: 'art', target: 'pk' }]))
    const meant = released(datatypePressAt(placeOf('art'), { x: 150, y: 140 }, reading, now), { x: 160, y: 140 })

    expect(meant.says).toBe('Out of Folder')
    expect('commands' in meant.release && meant.release.commands).toEqual(
      [{ op: 'diagram.part.disconnect', link: 'm1' }])
  })

  it('carries what a package holds when the package moves', () => {
    const now = session(diagram({}, [{ id: 'm1', conn_type: 'dt-package-member', source: 'dia', target: 'pk' }]))
    const meant = released(datatypePressAt(placeOf('pk'), { x: 500, y: 110 }, reading, now), { x: 520, y: 130 })

    expect('commands' in meant.release && meant.release.layout).toEqual({ kind: 'place',
      elements: { pk: { x: 420, y: 120 }, dia: { x: 120, y: 320 } } })
  })

  it('still draws a relation from a card’s edge', () => {
    const now = session(diagram())
    const drag = datatypePressAt(placeOf('art'), { x: 101, y: 140 }, reading, now)
    const meant = drag?.over(placeOf('dia'), { x: 150, y: 320 })

    expect(meant && 'says' in meant && meant.says).toBe('Artifact → Diagram')
  })
})

describe('the arrows on a data-type card', () => {
  it('move it one grid step as a layout step', () => {
    const step = datatypeNudge('art', 'ArrowRight', session(diagram()), reading)

    expect(step).toEqual({ commands: [], says: 'Move Artifact',
      layout: { kind: 'place', elements: { art: { x: 100 + GRID, y: 100 } } } })
  })

  it('leave a row to walk the rows', () => {
    expect(datatypeNudge('art::a1', 'ArrowDown', session(diagram()), reading)).toBeNull()
  })
})

describe('dragging a row by its grip (DT-11)', () => {
  const withRows: PictureReading = { ...reading, parts: [
    { node: 'art::a1', kind: 'row', box: { x: 100, y: 130, width: 120, height: 20 } },
    { node: 'art::a2', kind: 'row', box: { x: 100, y: 150, width: 120, height: 20 } },
  ] }

  it('moves the row to where the pointer is among the others, tagged with its new place', () => {
    const drag = datatypePressAt(placeOf('art'), { x: 110, y: 140 }, withRows, session(diagram()))

    const meant = released(drag, { x: 110, y: 168 })

    expect(meant.says).toBe('artifact_id → 2nd (was 1st)')
    expect(meant.release).toEqual({ commands: [{ op: 'diagram.subpart.move', node: 'art', collection: 'attributes',
      part: 'a1', to_index: 1 }] })
    expect(meant.marks).toEqual([{ line: { x1: 100, y1: 170, x2: 220, y2: 170 }, tone: 'slot' }])
  })

  it('means nothing while the row is where it was', () => {
    const drag = datatypePressAt(placeOf('art'), { x: 110, y: 140 }, withRows, session(diagram()))
    expect(drag?.over({ place: null, point: null }, { x: 110, y: 142 })).toBeNull()
  })

  it('leaves a press inside the card, off the grip, to move the card', () => {
    const drag = datatypePressAt(placeOf('art'), { x: 160, y: 140 }, withRows, session(diagram()))
    expect(released(drag, { x: 170, y: 140 }).says).toBe('Move Artifact')
  })
})
