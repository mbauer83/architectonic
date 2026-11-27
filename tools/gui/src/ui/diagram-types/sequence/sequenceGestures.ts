/**
 * The drags of a sequence canvas (SQ-7, SQ-9, SQ-13 – SQ-17, SQ-27; the drags at an edge are `sequenceEdgeDrags`'s):
 * a head dragged sideways reorders the lifelines, its messages following; a drag from a stem draws a message at the
 * height it is released — to another lifeline through the sort chooser, back onto itself as a self message, into
 * the paper beyond the outer lifelines as a lost message — and a drag from that paper onto a stem a found one; a
 * message dragged up or down moves in time, keeping its two lifelines. Each says where it goes in a tag ("new
 * message 7 of 10 — after ‘…’"), or why not (OD-refused-drop), a message onto a lifeline destroyed above while it is
 * drawn (SQ-13).
 */
import type { PictureReading } from '../../../domain/canvasPicture'
import type {
  CanvasGesture, CanvasSession, CanvasWhere, GestureAt, GestureMark, PicturePoint,
} from '../../lib/structureCanvases'
import { LIFELINE, MESSAGE, createMessage, messagesOf, named } from './sequenceContent'
import { edgePressAt } from './sequenceEdgeDrags'
import { type Drawn, type Geometry, type Head, geometry, quoted } from './sequenceGeometry'
import { headTo, messageTo } from './sequenceOrder'
import { nameOf } from './sequencePicture'
import { sortChooser } from './sequenceSorts'

/** How far beyond its stem a lifeline still takes a drop, and how far a self message must be dragged down. */
const REACH = 24
const SELF_TRAVEL = 10

/** The lifeline whose head or stem is under `x`, within reach. */
const headAt = (shape: Geometry, x: number): Head | null =>
  shape.heads.find((one) => Math.abs(one.x - x) <= REACH || (x >= one.head.x && x <= one.head.x + one.head.width))
  ?? null

/** Where a message released at height `y` goes among `messages` (all but the one moved): its index, and the y drawn. */
const slotAt = (session: CanvasSession, shape: Geometry, y: number, moving: string | null) => {
  const order = messagesOf(session.content).filter((one) => one.id !== moving)
  const drawn = shape.messages.filter((one) => one.node.id !== moving)
  const above = drawn.filter((one) => one.y < y)
  const last = above.at(-1)
  const next = drawn[above.length]
  const position = last ? order.indexOf(last.node) + 1 : 0
  const lineY = last && next ? (last.y + next.y) / 2 : last ? last.y + 14 : (next ? next.y - 18 : y)
  return { position, total: order.length + 1, after: last?.node ?? null, y: lineY }
}

const where = (slot: ReturnType<typeof slotAt>): string =>
  `${slot.position + 1} of ${slot.total}${slot.after ? ` — after ${quoted(nameOf(slot.after))}` : ' — first'}`

const zones = (shape: Geometry): GestureMark[] => [
  { box: { x: shape.left - 200, y: shape.top, width: 180, height: shape.bottom - shape.top }, tone: 'zone' },
  { box: { x: shape.right + 20, y: shape.top, width: 180, height: shape.bottom - shape.top }, tone: 'zone' },
]
const outside = (shape: Geometry, x: number): boolean => x < shape.left - 10 || x > shape.right + 10

/** A head dragged sideways: the slot between heads it lands in (SQ-7, SQ-27). */
const headDrag = (session: CanvasSession, shape: Geometry, moving: Head): CanvasGesture => ({
  over: (_where, at) => {
    const others = shape.heads.filter((one) => one !== moving)
    const to = others.filter((one) => one.x < at.x).length
    const step = headTo(session, moving.node.id, to)
    if (step === null) return null
    if ('refused' in step) return { refused: step.refused, marks: [{ box: moving.head, tone: 'dim' }] }
    const [before, after] = [others[to - 1], others[to]]
    const x = before && after ? (before.head.x + before.head.width + after.head.x) / 2
      : before ? before.head.x + before.head.width + 12 : (after?.head.x ?? at.x) - 12
    return { says: step.says, release: { commands: step.commands }, marks: [{ box: moving.head, tone: 'dim' },
      { line: { x1: x, y1: moving.head.y - 6, x2: x, y2: shape.bottom }, tone: 'slot' }] }
  },
})

/** A drag from a stem: a message to another lifeline, to itself, or lost in the paper (SQ-9, SQ-11, SQ-14, SQ-15). */
const stemDrag = (session: CanvasSession, shape: Geometry, from: Head, start: PicturePoint): CanvasGesture => ({
  over: (_where, at): GestureAt | null => {
    const slot = slotAt(session, shape, at.y, null)
    const at_ = { index: slot.position }
    const name = nameOf(from.node)
    const target = headAt(shape, at.x)
    if (target === from) {
      if (Math.abs(at.y - start.y) < SELF_TRAVEL) return null
      return { says: `self message ${where(slot)} — ${name} to itself`, marks: [{ line: { x1: from.x, y1: slot.y,
        x2: from.x + 40, y2: slot.y }, tone: 'ghost' }], release: { commands: [createMessage(session,
        { from: from.node.id, to: from.node.id }, { arrow: 'self' }, at_)] } }
    }
    if (target) {
      const ghost: GestureMark = { line: { x1: from.x, y1: slot.y, x2: target.x, y2: slot.y }, tone: 'ghost' }
      const chooser = sortChooser(session.content, { from: from.node.id, to: target.node.id },
        { position: slot.position, excluding: null, current: null },
        (sort) => [createMessage(session, { from: from.node.id, to: target.node.id }, { arrow: sort }, at_)])
      // No sort fits there (a lifeline destroyed above, S7): refused while it is drawn, not in the chooser (SQ-13).
      const none = chooser.options.every((option) => option.refused !== null)
      return none ? { refused: chooser.options[0]?.refused ?? '', marks: [ghost, { box: target.head, tone: 'dim' }] }
        : { says: `new message ${where(slot)}`, marks: [ghost, { box: target.head, tone: 'target' }],
          release: { follow: { chooser } } }
    }
    if (!outside(shape, at.x)) return null
    return { says: `lost message ${where(slot)} — from ${name}`, marks: [...zones(shape),
      { line: { x1: from.x, y1: slot.y, x2: at.x, y2: slot.y }, tone: 'ghost' }],
    release: { follow: { menu: { heading: 'Ends in empty paper', entries: [
      { kind: MESSAGE, label: `Lost message from ${name}`, commands: [createMessage(session,
        { from: from.node.id, to: null }, { arrow: 'lost' }, at_)] },
      { kind: MESSAGE, label: 'Cancel', key: 'Esc', commands: [] }] } } } }
  },
})

/** A drag from the paper beyond the outer lifelines onto a stem: a found message (SQ-15). */
const foundDrag = (session: CanvasSession, shape: Geometry): CanvasGesture => ({
  over: (_where, at) => {
    const target = headAt(shape, at.x)
    if (!target) return { refused: 'a found message goes onto the lifeline that receives it', marks: zones(shape) }
    const slot = slotAt(session, shape, at.y, null)
    return { says: `found message ${where(slot)} — to ${nameOf(target.node)}`, marks: [...zones(shape),
      { box: target.head, tone: 'target' }],
    release: { follow: { menu: { heading: 'Starts in empty paper', entries: [
      { kind: MESSAGE, label: `Found message to ${named(session.content, target.node.id)}`, commands: [
        createMessage(session, { from: null, to: target.node.id }, { arrow: 'found' }, { index: slot.position })] },
      { kind: MESSAGE, label: 'Cancel', key: 'Esc', commands: [] }] } } } }
  },
})

/** A message dragged up or down: it keeps its two lifelines and moves in time (SQ-16, SQ-17). */
const messageDrag = (session: CanvasSession, shape: Geometry, moving: Drawn): CanvasGesture => ({
  over: (_where, at) => {
    const slot = slotAt(session, shape, at.y, moving.node.id)
    const step = messageTo(session, moving.node.id, slot.position)
    if (step === null) return null
    const marks: GestureMark[] = [{ box: moving.box, tone: 'dim' }, { line: { x1: moving.box.x - 30, y1: slot.y,
      x2: moving.box.x + moving.box.width + 30, y2: slot.y }, tone: 'slot' }]
    return 'refused' in step ? { refused: step.refused, marks }
      : { says: step.says, marks, release: { commands: step.commands } }
  },
})

/** The drag a press at a place of a sequence picture begins, or null where none does. */
export const sequencePressAt = (
  { place }: CanvasWhere, at: PicturePoint, reading: PictureReading, session: CanvasSession,
): CanvasGesture | null => {
  const shape = geometry(reading, session)
  if (!shape.heads.length) return null
  const edge = edgePressAt(session, shape, at)
  if (edge) return edge
  if (place?.kind === MESSAGE) {
    const moving = shape.messages.find((one) => one.node.id === place.node)
    return moving ? messageDrag(session, shape, moving) : null
  }
  if (place?.kind === LIFELINE) {
    const head = shape.heads.find((one) => one.node.id === place.node)
    if (!head) return null
    return place.box.y === head.head.y && place.box.height === head.head.height
      ? headDrag(session, shape, head) : stemDrag(session, shape, head, at)
  }
  return place === null && outside(shape, at.x) && at.y > shape.top && at.y < shape.bottom
    ? foundDrag(session, shape) : null
}
