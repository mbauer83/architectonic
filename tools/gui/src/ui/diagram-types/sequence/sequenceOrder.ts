/**
 * Order on a sequence canvas (SQ-7, SQ-16, SQ-27, SQ-29, CC-K5, CC-K8): the reading order `Tab` follows — heads left to
 * right, then messages top to bottom, then fragments, notes and the rest in time order; the neighbour an arrow key
 * moves the focus to; and what `Alt`+arrow (or a drag) makes of a head or a message moved along its own axis.
 *
 * A head moved out of a participant box it sits inside is refused (SQ-27, OD-refused-drop) — "Take it out of ‹box›"
 * is in its menu; a head beside a box steps over the whole box. A message keeps its two lifelines; where it lands is
 * the server's to accept or refuse (a fragment's span, a create or a destroy), as for every step.
 */
import type { StructureContent, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { AddEntry } from '../../../domain/partCommands'
import type { CanvasArrow, CanvasSession, CanvasStep } from '../../lib/structureCanvases'
import { LIFELINE, MESSAGE, lifelinesOf, messagesOf, operandsOf } from './sequenceContent'
import { nameOf } from './sequencePicture'
import { placementRefusal } from './sequenceSorts'

const quoted = (text: string): string => `‘${text.length > 32 ? `${text.slice(0, 31)}…` : text}’`

/** Where a part anchored in time sits: the index of the message it follows or starts at; -1 before every message. */
const timeOf = (content: StructureContent, node: StructureNode): number => {
  const messages = messagesOf(content).map((one) => one.id)
  const first = operandsOf(node)[0]?.['start_message_id']
  const anchor = typeof first === 'string' ? first : node.fields['after_message_id']
  return typeof anchor === 'string' ? messages.indexOf(anchor) : messages.length
}

/** Heads, then messages, then everything else in time order (SQ-29). */
export const readingOrder = (session: CanvasSession): readonly string[] => {
  const { content } = session
  const rest = content.nodes.filter((node) => node.kind !== LIFELINE && node.kind !== MESSAGE)
    .map((node, index) => ({ node, index, time: timeOf(content, node) }))
    .sort((a, b) => a.time - b.time || a.index - b.index)
  return [...lifelinesOf(content), ...messagesOf(content), ...rest.map((one) => one.node)].map((node) => node.id)
}

const AXIS: Readonly<Record<string, readonly [CanvasArrow, CanvasArrow]>> = {
  [LIFELINE]: ['ArrowLeft', 'ArrowRight'],
  [MESSAGE]: ['ArrowUp', 'ArrowDown'],
}

const alongAxis = (node: StructureNode, arrow: CanvasArrow): -1 | 1 | null => {
  const [back, on] = AXIS[node.kind] ?? ['ArrowUp', 'ArrowDown']
  return arrow === back ? -1 : arrow === on ? 1 : null
}

/** The neighbour along the node's axis: heads ← →, messages ↑ ↓, the rest ↑ ↓ in reading order. */
export const neighbourOf = (id: string, arrow: CanvasArrow, session: CanvasSession): string | null => {
  const node = session.content.nodes.find((one) => one.id === id)
  const way = node ? alongAxis(node, arrow) : null
  if (!node || way === null) return null
  const row = node.kind === LIFELINE || node.kind === MESSAGE
    ? session.content.nodes.filter((one) => one.kind === node.kind).map((one) => one.id)
    : readingOrder(session).filter((one) => !session.content.nodes.some((other) => other.id === one
      && (other.kind === LIFELINE || other.kind === MESSAGE)))
  return row[row.indexOf(id) + way] ?? null
}

interface Box { readonly node: StructureNode; readonly members: readonly string[] }

/** Each participant box with the heads it frames, in order (first to last lifeline). */
const boxesOf = (content: StructureContent, order: readonly string[]): readonly Box[] =>
  content.nodes.filter((node) => node.kind === 'participant_box').flatMap((node) => {
    const first = order.indexOf(String(node.fields['first_lifeline_id'] ?? ''))
    const last = order.indexOf(String(node.fields['last_lifeline_id'] ?? ''))
    return first >= 0 && last >= first ? [{ node, members: order.slice(first, last + 1) }] : []
  })

const boxName = (box: Box): string =>
  (typeof box.node.fields['label'] === 'string' && box.node.fields['label'] ? box.node.fields['label'] : 'its box')

const moved = (order: readonly string[], id: string, to: number): readonly string[] => {
  const rest = order.filter((one) => one !== id)
  return [...rest.slice(0, to), id, ...rest.slice(to)]
}

/** Whether a box's members still stand together in `order`, and nothing else stands among them. */
const together = (order: readonly string[], members: readonly string[]): boolean => {
  const at = members.map((one) => order.indexOf(one))
  return Math.max(...at) - Math.min(...at) === members.length - 1
}

/** The edit that keeps a box's first and last lifeline at its edges once its members are reordered. */
const reframed = (box: Box, order: readonly string[]): PartCommand[] => {
  const inOrder = order.filter((one) => box.members.includes(one))
  const [first, last] = [inOrder[0], inOrder[inOrder.length - 1]]
  return first === box.members[0] && last === box.members[box.members.length - 1] ? []
    : [{ op: 'diagram.part.edit', node: box.node.id, fields: { first_lifeline_id: first, last_lifeline_id: last } }]
}

/** A head moved to `to` (its index once moved): the step, refused where a box would lose, gain or split a member. */
export const headTo = (session: CanvasSession, id: string, to: number): CanvasStep | null => {
  const order = lifelinesOf(session.content).map((one) => one.id)
  const from = order.indexOf(id)
  if (from < 0 || to === from || to < 0 || to >= order.length) return null
  const name = nameOf(lifelinesOf(session.content)[from])
  const next = moved(order, id, to)
  const boxes = boxesOf(session.content, order)
  const split = boxes.find((box) => !together(next, box.members))
  if (split) {
    return { refused: split.members.includes(id)
      ? `${name} is in the box ${boxName(split)}; moving it there would split the box`
      : `${name} would land inside the box ${boxName(split)}; drop it beside the box` }
  }
  return { commands: [{ op: 'diagram.part.move', node: id, at: { index: to } },
    ...boxes.flatMap((box) => reframed(box, next))],
  says: `${name} → position ${to + 1} (was ${from + 1})` }
}

/**
 * "Take it out of ‹box›" (SQ-27): the head goes just right of the box, which closes up behind it; a box left with
 * no head goes too.
 */
export const outOfBox = (session: CanvasSession, id: string): AddEntry[] => {
  const order = lifelinesOf(session.content).map((one) => one.id)
  const box = boxesOf(session.content, order).find((one) => one.members.includes(id))
  if (!box) return []
  const rest = box.members.filter((one) => one !== id)
  const after = order.filter((one) => one !== id).indexOf(box.members[box.members.length - 1] === id
    ? rest[rest.length - 1] ?? '' : box.members[box.members.length - 1]) + 1
  const reframe: PartCommand[] = rest.length === 0 ? [{ op: 'diagram.part.remove', node: box.node.id }]
    : [{ op: 'diagram.part.edit', node: box.node.id,
      fields: { first_lifeline_id: rest[0], last_lifeline_id: rest[rest.length - 1] } }]
  return [{ kind: LIFELINE, label: `Take it out of ${boxName(box)}`,
    commands: [...(after > 0 ? [{ op: 'diagram.part.move', node: id, at: { index: after } } as const] : []),
      ...reframe] }]
}

/** `Alt`+← / → on a head: one place along, or over a whole box it is beside. */
const headStep = (session: CanvasSession, id: string, way: -1 | 1): CanvasStep | null => {
  const order = lifelinesOf(session.content).map((one) => one.id)
  const from = order.indexOf(id)
  const boxes = boxesOf(session.content, order)
  const inside = boxes.some((box) => box.members.includes(id))
  const beside = inside ? undefined : boxes.find((box) => box.members.includes(order[from + way] ?? ''))
  const to = beside ? order.indexOf(beside.members[way === 1 ? beside.members.length - 1 : 0]) : from + way
  return headTo(session, id, to)
}

type Span = readonly [number, number]

/** Why the fragments could not stand with the messages in `order`: one ending before it starts, or two crossing. */
export const fragmentRefusal = (content: StructureContent, order: readonly string[]): string | null => {
  const fragments = content.nodes.filter((node) => node.kind === 'grouping').map((node) => ({ node,
    spans: operandsOf(node).map((one): Span => [order.indexOf(String(one['start_message_id'])),
      order.indexOf(String(one['end_message_id']))]) }))
  const inverted = fragments.find((one) => one.spans.some(([start, end]) => start > end))
  if (inverted) {
    return `the ${String(inverted.node.fields['kind'])} would end before it starts: drag its edge instead`
  }
  const whole = fragments.map((one) => ({ node: one.node, span: [Math.min(...one.spans.map((s) => s[0])),
    Math.max(...one.spans.map((s) => s[1]))] as Span }))
  const crossing = whole.flatMap((a) => whole.filter((b) => a !== b && a.span[0] < b.span[0] && b.span[0] <= a.span[1]
    && a.span[1] < b.span[1]).map((b) => [a, b] as const))[0]
  return crossing ? `the ${String(crossing[0].node.fields['kind'])} and the ${String(crossing[1].node.fields['kind'])
  } would cross: fragments nest or stay apart` : null
}

/**
 * A message moved to `to` (its index once moved): it keeps its lifelines; the tag says where it lands. Refused where
 * a fragment's span would break (S10) or a lifeline's create or destroy would no longer be first or last (S6, S7).
 */
export const messageTo = (session: CanvasSession, id: string, to: number): CanvasStep | null => {
  const messages = messagesOf(session.content)
  const from = messages.findIndex((one) => one.id === id)
  if (from < 0 || to === from || to < 0 || to >= messages.length) return null
  const order = moved(messages.map((one) => one.id), id, to)
  const refused = placementRefusal(session.content, messages[from], to) ?? fragmentRefusal(session.content, order)
  if (refused) return { refused }
  const others = messages.filter((one) => one.id !== id)
  const next = others[to]
  const where = next ? `before ${quoted(nameOf(next))}` : `after ${quoted(nameOf(others[others.length - 1]))}`
  return { commands: [{ op: 'diagram.part.move', node: id, at: { index: to } }],
    says: `${quoted(nameOf(messages[from]))} → ${to + 1} (was ${from + 1}): ${where}` }
}

/** `Alt`+arrow on a head or a message (CC-K5); nothing on a kind whose place is not an order of its own. */
export const stepOf = (id: string, arrow: CanvasArrow, session: CanvasSession): CanvasStep | null => {
  const node = session.content.nodes.find((one) => one.id === id)
  const way = node ? alongAxis(node, arrow) : null
  if (!node || way === null) return null
  if (node.kind === LIFELINE) return headStep(session, id, way)
  if (node.kind === MESSAGE) return messageTo(session, id, messagesOf(session.content).indexOf(node) + way)
  return null
}
