/**
 * Reading a sequence diagram's own content for its canvas, and the part commands its menus propose: lifelines in
 * array order (left to right), messages in array order (top to bottom), each message's two ends, and the creates,
 * edits and removals the menus offer. The rules those commands must keep are the declaration's; the server applies
 * them (`parts/preview`, Save) and refuses what breaks one.
 */
import type { CanvasSession } from '../../lib/structureCanvases'
import type { InsertionAt } from '../../../domain/canvasPicture'
import type { StructureContent, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import { nameOf } from './sequencePicture'

export const LIFELINE = 'lifeline'
export const MESSAGE = 'message'
export const FROM = 'seq-from'
export const TO = 'seq-to'

export const lifelinesOf = (content: StructureContent): readonly StructureNode[] =>
  content.nodes.filter((node) => node.kind === LIFELINE)
export const messagesOf = (content: StructureContent): readonly StructureNode[] =>
  content.nodes.filter((node) => node.kind === MESSAGE)

/** The lifeline a message runs from (`seq-from`) or to (`seq-to`), or null. */
export const endOf = (content: StructureContent, message: string, connection: string): string | null =>
  content.links.find((link) => link.source === message && link.connection === connection)?.target ?? null

export const named = (content: StructureContent, id: string | null): string => {
  const node = id === null ? undefined : content.nodes.find((one) => one.id === id)
  return node ? nameOf(node) : '…'
}

/** A stored text field of a part or operand, or '' where it holds no text. */
export const textOf = (record: Readonly<Record<string, unknown>>, key: string): string => {
  const value = record[key]
  return typeof value === 'string' ? value : ''
}

export const sortOf = (message: StructureNode): string => {
  const sort = message.fields['arrow']
  return typeof sort === 'string' && sort ? sort : 'sync'
}

/** Where `at` puts a new message among the messages: its index once inserted. */
export const positionOf = (content: StructureContent, at: InsertionAt | null): number => {
  const messages = messagesOf(content)
  if (at === null) return messages.length
  if ('index' in at) return Math.min(at.index, messages.length)
  const after = messages.findIndex((one) => one.id === at.after)
  return after < 0 ? messages.length : after + 1
}

/** Whether a message touches a lifeline at either end. */
export const touches = (content: StructureContent, message: string, lifeline: string): boolean =>
  endOf(content, message, FROM) === lifeline || endOf(content, message, TO) === lifeline

/** "Author → Write Surface ‘create’" — how a message is named in a list. */
export const messageWords = (content: StructureContent, message: StructureNode): string => {
  const from = endOf(content, message.id, FROM)
  const to = endOf(content, message.id, TO)
  const label = typeof message.fields['label'] === 'string' && message.fields['label'] ? message.fields['label'] : ''
  return `${from ? named(content, from) : '●'} → ${to ? named(content, to) : '●'}${label ? ` ‘${label}’` : ''}`
}

/**
 * "Lifeline 1", "Actor 2", … — the first free one, since lifelines are unique by label. It is what the name field
 * holds when the new head is named in place (SQ-2), not a name the author is left with.
 */
const freshLabel = (content: StructureContent, noun: string): string => {
  const taken = new Set(lifelinesOf(content).map(nameOf))
  const called = (n: number): string => `${noun.charAt(0).toUpperCase()}${noun.slice(1).toLowerCase()} ${n}`
  const free = (n: number): string => (taken.has(called(n)) ? free(n + 1) : called(n))
  return free(1)
}

export const createLifeline = (
  session: CanvasSession, index: number, participant: string | null,
): PartCommand => ({
  op: 'diagram.part.create', node: session.mint(LIFELINE), kind: LIFELINE, at: { index },
  fields: { label: freshLabel(session.content, participant ?? session.labelOf(LIFELINE)),
    ...(participant ? { participant_type: participant } : {}) },
})

export const createMessage = (
  session: CanvasSession, ends: { readonly from: string | null; readonly to: string | null },
  fields: Readonly<Record<string, unknown>>, at: InsertionAt | null,
): PartCommand => {
  const node = session.mint(MESSAGE)
  return {
    op: 'diagram.part.create', node, kind: MESSAGE, fields,
    ends: [
      ...(ends.from ? [{ connection: FROM, node: ends.from, link: `${node}-from` }] : []),
      ...(ends.to ? [{ connection: TO, node: ends.to, link: `${node}-to` }] : []),
    ],
    ...(at ? { at } : {}),
  }
}

/** A part anchored in time after a message (a note, a reference, a divider, a delay). */
export const createAnchored = (
  session: CanvasSession, kind: string, fields: Readonly<Record<string, unknown>>, at: InsertionAt | null,
): PartCommand => ({
  op: 'diagram.part.create', node: session.mint(kind), kind,
  fields: { ...fields, ...(at && 'after' in at ? { after_message_id: at.after } : {}) },
})

/** One operand of a fragment: its guard and the first and last message it spans. */
export type Operand = Readonly<Record<string, unknown>>

/** A fragment's operands as stored, each a record (anything else in the array is not one). */
export const operandsOf = (fragment: StructureNode): readonly Operand[] =>
  (Array.isArray(fragment.fields['operands']) ? fragment.fields['operands'] as readonly unknown[] : [])
    .filter((one): one is Operand => typeof one === 'object' && one !== null)

export const editPart = (node: string, fields: Readonly<Record<string, unknown>>): PartCommand =>
  ({ op: 'diagram.part.edit', node, fields })

export const removePart = (node: string): PartCommand => ({ op: 'diagram.part.remove', node })

/** Each lifeline's activations still open just before message `index` (opened by `++`, closed by `--`). */
export const openActivations = (content: StructureContent, index: number): ReadonlyMap<string, number> =>
  messagesOf(content).slice(0, index).reduce((open, message) => {
    const target = endOf(content, message.id, TO)
    const source = endOf(content, message.id, FROM)
    const next = new Map(open)
    if (message.fields['deactivate_source'] === true && source) {
      next.set(source, Math.max(0, (next.get(source) ?? 0) - 1))
    }
    if (message.fields['activate_target'] === true && target) next.set(target, (next.get(target) ?? 0) + 1)
    return next
  }, new Map<string, number>())
