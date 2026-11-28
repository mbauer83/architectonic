/**
 * The drags at an edge of something drawn on a sequence canvas: an activation bar's foot (SQ-19) and a fragment's
 * top or bottom edge (SQ-23, SQ-24). Both snap — a foot to a later message its lifeline sends, an edge to a message
 * boundary — and both are judged on the content as it would be once released, by the readers the canvas already
 * has: the close a moved flag makes (`closingOf`), and whether the fragments still nest or stay apart
 * (`fragmentRefusal`). Anywhere else the drag is refused with why (OD-refused-drop).
 */
import type { StructureContent, StructureNode } from '../../../domain/structureOffers'
import type { CanvasGesture, CanvasSession, GestureMark, PicturePoint } from '../../lib/structureCanvases'
import { closingOf } from './sequenceActivations'
import { FROM, TO, editPart, endOf, messagesOf, named, operandsOf } from './sequenceContent'
import { fragmentHeading } from './sequenceFragmentMenus'
import { type Drawn, type Geometry, quoted } from './sequenceGeometry'
import { fragmentRefusal } from './sequenceOrder'
import { nameOf } from './sequencePicture'

/** How near a bar's foot or a fragment's edge a press must be, and how near a message the foot snaps to it. */
const GRIP = 6
const SNAP = 12

const withFields = (content: StructureContent, id: string, fields: Readonly<Record<string, unknown>>) => ({
  ...content, nodes: content.nodes.map((node) => (node.id === id ? { ...node, fields: { ...node.fields, ...fields } }
    : node)),
})

interface Bar { readonly opening: StructureNode; readonly lifeline: string; readonly x: number; readonly foot: number }

/** Each activation drawn, innermost last: its opening message, its lifeline, and where its foot is drawn. */
const barsOf = (session: CanvasSession, shape: Geometry): readonly Bar[] =>
  messagesOf(session.content).filter((one) => one.fields['activate_target'] === true).flatMap((opening): Bar[] => {
    const lifeline = endOf(session.content, opening.id, TO)
    const head = shape.heads.find((one) => one.node.id === lifeline)
    const close = closingOf(session.content, opening)
    const foot = close ? shape.messages.find((one) => one.node.id === close.id)?.y : shape.bottom
    return lifeline && head && foot !== undefined ? [{ opening, lifeline, x: head.x, foot }] : []
  })

/** A bar's foot dragged to a later message its lifeline sends: the close moves there (SQ-19). */
const footDrag = (session: CanvasSession, shape: Geometry, bar: Bar): CanvasGesture => {
  const { content } = session
  const current = closingOf(content, bar.opening)
  const cleared = current ? withFields(content, current.id, { deactivate_source: null }) : content
  const closesHere = (one: Drawn): boolean => endOf(content, one.node.id, FROM) === bar.lifeline
    && closingOf(withFields(cleared, one.node.id, { deactivate_source: true }), bar.opening)?.id === one.node.id
  const name = named(content, bar.lifeline)
  return {
    cursor: 'ns-resize',
    over: (_where, at) => {
      const near = shape.messages.filter((one) => Math.abs(one.y - at.y) <= SNAP)
        .sort((a, b) => Math.abs(a.y - at.y) - Math.abs(b.y - at.y))[0]
      const marks: GestureMark[] = [{ line: { x1: bar.x, y1: bar.foot, x2: bar.x, y2: at.y }, tone: 'ghost' }]
      if (near && near.node.id === current?.id) return null
      if (!near || !closesHere(near)) {
        return { refused: `an activation of ${name} closes on a message ${name} sends`, marks }
      }
      return { says: `close here: ${name} sends ${quoted(nameOf(near.node))}`,
        marks: [...marks, { box: near.box, tone: 'target' }],
        release: { commands: [...(current ? [editPart(current.id, { deactivate_source: null })] : []),
          editPart(near.node.id, { deactivate_source: true })] } }
    },
  }
}

type Edge = 'top' | 'bottom'

/** A fragment's edge dragged to a message boundary: its first operand starts, or its last ends, there (SQ-23). */
const edgeDrag = (session: CanvasSession, shape: Geometry, fragment: StructureNode, edge: Edge): CanvasGesture => {
  const operands = operandsOf(fragment)
  const order = messagesOf(session.content).map((one) => one.id)
  const box = shape.boxes(fragment.id)[0]
  return {
    cursor: 'ns-resize',
    over: (_where, at) => {
      const message = edge === 'top' ? shape.messages.find((one) => one.y > at.y)
        : shape.messages.filter((one) => one.y < at.y).at(-1)
      const key = edge === 'top' ? 'start_message_id' : 'end_message_id'
      const changed = edge === 'top' ? 0 : operands.length - 1
      if (!message || !box || operands[changed]?.[key] === message.node.id) return null
      const next = operands.map((one, index) => (index === changed ? { ...one, [key]: message.node.id } : one))
      const y = edge === 'top' ? message.box.y - 4 : message.y + 4
      const marks: GestureMark[] = [{ line: { x1: box.x, y1: y, x2: box.x + box.width, y2: y }, tone: 'slot' }]
      const refused = fragmentRefusal(withFields(session.content, fragment.id, { operands: next }), order)
      if (refused) return { refused, marks }
      const [first, last] = [next[0]?.['start_message_id'], next.at(-1)?.['end_message_id']]
        .map((id) => named(session.content, String(id)))
      return { says: `${fragmentHeading(fragment)} → ${quoted(first)} – ${quoted(last)}`, marks,
        release: { commands: [editPart(fragment.id, { operands: next })] } }
    },
  }
}

/** The edge drag a press begins — a bar's foot, a fragment's top or bottom edge — or null where it is on none. */
export const edgePressAt = (session: CanvasSession, shape: Geometry, at: PicturePoint): CanvasGesture | null => {
  const bar = barsOf(session, shape).filter((one) => Math.abs(one.x - at.x) <= GRIP
    && Math.abs(one.foot - at.y) <= GRIP).at(-1)
  if (bar) return footDrag(session, shape, bar)
  const fragments = session.content.nodes.filter((node) => node.kind === 'grouping').flatMap((node) => {
    const box = shape.boxes(node.id)[0]
    const inside = box && at.x >= box.x && at.x <= box.x + box.width
    const edge: Edge | null = !inside ? null : Math.abs(at.y - box.y) <= GRIP ? 'top'
      : Math.abs(at.y - (box.y + box.height)) <= GRIP ? 'bottom' : null
    return edge ? [{ node, edge }] : []
  })
  const found = fragments.at(-1)
  return found ? edgeDrag(session, shape, found.node, found.edge) : null
}
