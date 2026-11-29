/**
 * Resizing a data-type card (DT-28, as B107 resizes an ArchiMate element): a selected card shows handles on its right
 * side, its bottom and its bottom-right corner (sketch `rh-w`, `rh-s`, `rh-se`); dragging one sizes the card from
 * its top-left corner, which stays. A card is never made smaller than its rows need — the size the picture reader
 * found room for (`least`) — and the server draws it no smaller either (`card_drawing`). Where the handles sit and how
 * a handle's drag sizes the box are ArchiMate's own (`handlesOf`, `resizedExtent`).
 */
import {
  type PictureBox, type PicturePlace, type PictureReading, boxOfExtent, extentOfBox,
} from '../../../domain/canvasPicture'
import { type Handle, resizedExtent } from '../../../domain/layout/canvasArrangement'
import { handlesOf } from '../../components/canvas/canvasDrawing'
import type { CanvasGesture, CanvasSession, GestureAt, PicturePoint } from '../../lib/structureCanvases'
import type { StructureNode } from '../../../domain/structureOffers'
import { CLASSIFIER, nameOf } from './datatypeContent'

/** How near a handle's middle a press takes the handle. */
const REACH = 6

/** A handle's size on the picture. */
const SIZE = 8

/** The handles a card shows, of the eight an ArchiMate element shows: those that keep its top-left corner. */
const CURSORS = { e: 'ew-resize', se: 'nwse-resize', s: 'ns-resize' } as const
type CardHandle = keyof typeof CURSORS

const isCardHandle = (handle: Handle): handle is CardHandle => handle in CURSORS

/** Where a card drawn in `box` shows each of its handles, as ArchiMate places an element's (`handlesOf`). */
const middles = (box: PictureBox): readonly { readonly handle: CardHandle; readonly at: PicturePoint }[] =>
  handlesOf(extentOfBox(box)).flatMap(({ handle, at }) => (isCardHandle(handle) ? [{ handle, at }] : []))

/** The handle of a card drawn in `box` a press at `at` takes, or null. */
const handleAt = (box: PictureBox, at: PicturePoint): CardHandle | null =>
  middles(box).find((one) => Math.abs(one.at.x - at.x) <= REACH && Math.abs(one.at.y - at.y) <= REACH)?.handle
    ?? null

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
  return place ? middles(place.box).map(({ at }) =>
    ({ x: at.x - SIZE / 2, y: at.y - SIZE / 2, width: SIZE, height: SIZE })) : []
}

/** Resizing the card at `place` by its `handle`, from the pointer's travel from `start`. */
const resizeDrag = ({ card, place }: Card, handle: CardHandle, start: PicturePoint): CanvasGesture => {
  const { box } = place
  const least = place.least ?? { width: box.width, height: box.height }
  return {
    cursor: CURSORS[handle],
    over: (_where, at): GestureAt => {
      const sized = boxOfExtent(resizedExtent(extentOfBox(box), handle, at.x - start.x, at.y - start.y,
        { across: least.width, down: least.height }))
      const placed = { x: Math.round(sized.x), y: Math.round(sized.y), w: Math.round(sized.width),
        h: Math.round(sized.height) }
      return { says: `Resize ${nameOf(card)}`, marks: [{ box: sized, tone: 'zone' }],
        release: { commands: [], layout: { kind: 'place', elements: { [place.node]: placed } } } }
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
