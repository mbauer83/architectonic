/**
 * Resizing a data-type card (DT-28, as B107 resizes an ArchiMate element): a selected card shows handles on its right
 * side, its bottom and its bottom-right corner (sketch `rh-w`, `rh-s`, `rh-se`), drawn a fixed size on screen and
 * taken by a press on the handle itself, as ArchiMate's are; dragging one sizes the card from
 * its top-left corner, which stays. A card is never made smaller than its rows need — the size the picture reader
 * found room for (`least`) — and the server draws it no smaller either (`card_drawing`). Where the handles sit and how
 * a handle's drag sizes the box are ArchiMate's own (`handlesOf`, `resizedExtent`).
 */
import {
  type PictureBox, type PicturePlace, type PictureReading, boxOfExtent, extentOfBox,
} from '../../../domain/canvasPicture'
import { type Handle, resizedExtent } from '../../../domain/layout/canvasArrangement'
import { handlesOf } from '../../components/canvas/canvasDrawing'
import type {
  CanvasGesture, CanvasHandle, CanvasSession, CanvasWhere, GestureAt, PicturePoint,
} from '../../lib/structureCanvases'
import type { StructureNode } from '../../../domain/structureOffers'
import { CLASSIFIER, nameOf } from './datatypeContent'

/** The handles a card shows, of the eight an ArchiMate element shows: those that keep its top-left corner. */
const CURSORS = { e: 'ew-resize', se: 'nwse-resize', s: 'ns-resize' } as const
type CardHandle = keyof typeof CURSORS

const isCardHandle = (handle: Handle): handle is CardHandle => handle in CURSORS

/** Where the card `node`, drawn in `box`, shows each of its handles, as ArchiMate places an element's. */
const handlesAt = (node: string, box: PictureBox): readonly CanvasHandle[] =>
  handlesOf(extentOfBox(box)).filter(({ handle }) => isCardHandle(handle)).map(({ handle, at }) =>
    ({ node, handle, at }))

interface Card { readonly card: StructureNode; readonly place: PicturePlace }

const cardOf = (session: CanvasSession, reading: PictureReading, node: string): Card | null => {
  const card = session.content.nodes.find((one) => one.id === node && one.kind === CLASSIFIER)
  const place = card ? reading.places.find((one) => one.node === node) : undefined
  return card && place ? { card, place } : null
}

/** The handles a selection shows: a card's three, where it is the one thing selected; none otherwise. */
export const datatypeHandles = (
  selected: readonly string[], reading: PictureReading, session: CanvasSession,
): readonly CanvasHandle[] => {
  const place = selected.length === 1 ? cardOf(session, reading, selected[0])?.place : null
  return place ? handlesAt(place.node, place.box) : []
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
      return { says: `Resize ${nameOf(card)}`, marks: [{ box: sized, tone: 'carried' }],
        release: { commands: [], layout: { kind: 'place', elements: { [place.node]: placed } } } }
    },
  }
}

/** The resize a press at `at` on one of a card's handles starts (`pressed`), or null for any other handle. */
export const resizeAt = (
  pressed: NonNullable<CanvasWhere['handle']>, at: PicturePoint, reading: PictureReading, session: CanvasSession,
): CanvasGesture | null => {
  const found = cardOf(session, reading, pressed.node)
  return found && isCardHandle(pressed.handle) ? resizeDrag(found, pressed.handle, at) : null
}
