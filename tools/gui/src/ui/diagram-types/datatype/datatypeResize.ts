/**
 * Resizing a data-type card (DT-28, as B107 resizes an ArchiMate element): a selected card shows handles on its right
 * side, its bottom and its bottom-right corner (sketch `rh-w`, `rh-s`, `rh-se`); dragging one sizes the card from
 * its top-left corner, which stays. A card is never made smaller than its rows need — the size the picture reader
 * found room for (`least`) — and the server draws it no smaller either (`card_drawing`).
 */
import type { PictureBox, PicturePlace, PictureReading } from '../../../domain/canvasPicture'
import type { CanvasGesture, CanvasSession, GestureAt, PicturePoint } from '../../lib/structureCanvases'
import type { StructureNode } from '../../../domain/structureOffers'
import { CLASSIFIER, nameOf } from './datatypeContent'

/** How near a handle's middle a press takes the handle. */
const REACH = 6

/** A handle's size on the picture. */
const SIZE = 8

const HANDLES = ['se', 'e', 's'] as const
type Handle = typeof HANDLES[number]

const CURSORS = { e: 'ew-resize', s: 'ns-resize', se: 'nwse-resize' } as const

const middles = (box: PictureBox): Readonly<Record<Handle, PicturePoint>> => ({
  e: { x: box.x + box.width, y: box.y + box.height / 2 },
  s: { x: box.x + box.width / 2, y: box.y + box.height },
  se: { x: box.x + box.width, y: box.y + box.height },
})

/** The handle of a card drawn in `box` a press at `at` takes, or null. */
export const handleAt = (box: PictureBox, at: PicturePoint): Handle | null => {
  const near = middles(box)
  return HANDLES.find((handle) => Math.abs(near[handle].x - at.x) <= REACH && Math.abs(near[handle].y - at.y) <= REACH)
    ?? null
}

interface Card { readonly card: StructureNode; readonly place: PicturePlace }

const cardOf = (session: CanvasSession, reading: PictureReading, node: string): Card | null => {
  const card = session.content.nodes.find((one) => one.id === node && one.kind === CLASSIFIER)
  const place = card ? reading.places.find((one) => one.node === node) : undefined
  return card && place ? { card, place } : null
}

/** The handles a selection shows: a card's three, where it is the one thing selected; none otherwise. */
export const datatypeHandles = (
  selected: readonly string[], reading: PictureReading, session: CanvasSession,
): readonly PictureBox[] => {
  const place = selected.length === 1 ? cardOf(session, reading, selected[0])?.place : null
  return place ? Object.values(middles(place.box)).map((middle) =>
    ({ x: middle.x - SIZE / 2, y: middle.y - SIZE / 2, width: SIZE, height: SIZE })) : []
}

/** Resizing the card at `place` by its `handle`, from the pointer's travel from `start`. */
const resizeDrag = ({ card, place }: Card, handle: Handle, start: PicturePoint): CanvasGesture => {
  const { box } = place
  const least = place.least ?? { width: box.width, height: box.height }
  return {
    cursor: CURSORS[handle],
    over: (_where, at): GestureAt => {
      const width = handle === 's' ? box.width : Math.max(least.width, box.width + at.x - start.x)
      const height = handle === 'e' ? box.height : Math.max(least.height, box.height + at.y - start.y)
      const sized = { x: Math.round(box.x), y: Math.round(box.y), w: Math.round(width), h: Math.round(height) }
      return { says: `Resize ${nameOf(card)}`, marks: [{ box: { ...box, width, height }, tone: 'zone' }],
        release: { commands: [], layout: { kind: 'place', elements: { [place.node]: sized } } } }
    },
  }
}

/** The resize a press on a handle of the one selected card starts, or null. */
export const resizeAt = (
  node: string, at: PicturePoint, reading: PictureReading, session: CanvasSession, selected: readonly string[],
): CanvasGesture | null => {
  const found = selected.length === 1 && selected[0] === node ? cardOf(session, reading, node) : null
  const handle = found ? handleAt(found.place.box, at) : null
  return found && handle ? resizeDrag(found, handle, at) : null
}
