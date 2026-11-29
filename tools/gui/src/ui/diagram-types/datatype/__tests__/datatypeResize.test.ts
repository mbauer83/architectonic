/**
 * Resizing a data-type card (DT-28): the one selected card shows three handles; a press on one — the canvas says which
 * handle was pressed, as it draws them a fixed size on screen — sizes the card from its top-left corner, never below
 * the room its rows need; elsewhere on the card the press moves it as before.
 */
import { describe, expect, it } from 'vitest'
import type { PictureReading } from '../../../../domain/canvasPicture'
import type { CanvasWhere, GestureAt } from '../../../lib/structureCanvases'
import { datatypePressAt } from '../datatypeGestures'
import { datatypeHandles } from '../datatypeResize'
import { type Handle, resizedExtent } from '../../../../domain/layout/canvasArrangement'
import { diagram, session } from './datatypeSession'

const reading: PictureReading = {
  places: [{ node: 'art', kind: 'classifier', box: { x: 100, y: 100, width: 120, height: 80 },
    least: { width: 110, height: 70 } }],
  points: [],
}
const art: CanvasWhere = { place: reading.places[0], point: null }
/** A press on the card's handle `handle`, as the canvas reports one. */
const on = (handle: Handle): CanvasWhere => ({ ...art, handle: { node: 'art', handle } })

const meant = (at: GestureAt | null | undefined): Extract<GestureAt, { says: string }> => {
  if (!at || !('says' in at)) throw new Error(`not admitted: ${JSON.stringify(at)}`)
  return at
}

describe('resizing a card', () => {
  it('shows its three handles only while it is the one thing selected', () => {
    const now = session(diagram())

    expect(datatypeHandles(['art'], reading, now)).toEqual([
      { node: 'art', handle: 'e', at: { x: 220, y: 140 } }, { node: 'art', handle: 'se', at: { x: 220, y: 180 } },
      { node: 'art', handle: 's', at: { x: 160, y: 180 } }])
    expect(datatypeHandles(['art', 'dia'], reading, now)).toEqual([])
  })

  it('sizes the card from its corner by the bottom-right handle, as one layout step', () => {
    const drag = datatypePressAt(on('se'), { x: 220, y: 180 }, reading, session(diagram()), ['art'])

    const over = meant(drag?.over({ place: null, point: null }, { x: 260, y: 200 }))

    expect(drag?.cursor).toBe('nwse-resize')
    expect(over.says).toBe('Resize Artifact')
    expect(over.release).toEqual({ commands: [], layout: { kind: 'place',
      elements: { art: { x: 100, y: 100, w: 160, h: 100 } } } })
  })

  it('keeps the room its rows need, and the other side as it is', () => {
    const drag = datatypePressAt(on('e'), { x: 220, y: 140 }, reading, session(diagram()), ['art'])

    const over = meant(drag?.over({ place: null, point: null }, { x: 150, y: 400 }))

    expect(drag?.cursor).toBe('ew-resize')
    expect(over.release).toMatchObject({ layout: { elements: { art: { w: 110, h: 80 } } } })
  })

  it('sizes a card as ArchiMate sizes an element by the same handle', () => {
    const drag = datatypePressAt(on('s'), { x: 160, y: 180 }, reading, session(diagram()), ['art'])

    const over = meant(drag?.over({ place: null, point: null }, { x: 400, y: 150 }))

    expect(drag?.cursor).toBe('ns-resize')
    expect(over.release).toEqual({ commands: [], layout: { kind: 'place', elements: {
      art: { x: 100, y: 100, w: 120, h: 70 } } } })
    expect(resizedExtent({ left: 100, top: 100, right: 220, bottom: 180 }, 's', 240, -30,
      { across: 110, down: 70 })).toEqual({ left: 100, top: 100, right: 220, bottom: 170 })
  })

  it('takes no handle a card does not show', () => {
    expect(datatypePressAt(on('nw'), { x: 100, y: 100 }, reading, session(diagram()), ['art'])).toBeNull()
  })

  it('draws a relation from the edge of a card that is not selected, as before', () => {
    const drag = datatypePressAt(art, { x: 218, y: 140 }, reading, session(diagram()), [])

    expect(drag).not.toBeNull()
    expect(drag?.cursor).toBeUndefined()
  })
})
