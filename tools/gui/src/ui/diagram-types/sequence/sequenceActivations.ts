/**
 * Activations on a sequence canvas (SQ-18, SQ-28): an activation opens on a message's receiver
 * (`activate_target`) and closes on a later message that lifeline sends (`deactivate_source`), innermost first.
 * Deleting a message that opens one says so before it is made — the activation goes, the message that closed it no
 * longer closes anything and its flag is cleared (an unmatched close is refused), and a fragment it bounded moves
 * inward — and an activation left open is tagged where its lifeline ends (legal UML, not refused).
 */
import type { Confirmation } from '../../../domain/canvasMenu'
import type { PictureReading } from '../../../domain/canvasPicture'
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureContent, StructureNode } from '../../../domain/structureOffers'
import type { CanvasNotice, CanvasSession } from '../../lib/structureCanvases'
import {
  FROM, MESSAGE, TO, editPart, endOf, messagesOf, named, openActivations, operandsOf, removePart, textOf,
} from './sequenceContent'
import { nameOf } from './sequencePicture'

const quoted = (text: string): string => `‘${text.length > 32 ? `${text.slice(0, 31)}…` : text}’`

/** The later message that closes the activation `opening` opens on its receiver, or null where none does. */
export const closingOf = (content: StructureContent, opening: StructureNode): StructureNode | null => {
  const lifeline = endOf(content, opening.id, TO)
  const messages = messagesOf(content)
  const after = messages.slice(messages.indexOf(opening) + 1)
  const found = after.reduce<{ depth: number; close: StructureNode | null }>((walk, one) => {
    if (walk.close || lifeline === null) return walk
    const closes = one.fields['deactivate_source'] === true && endOf(content, one.id, FROM) === lifeline
    const opens = one.fields['activate_target'] === true && endOf(content, one.id, TO) === lifeline
    const depth = walk.depth - (closes ? 1 : 0)
    return depth < 0 ? { depth, close: one } : { depth: depth + (opens ? 1 : 0), close: null }
  }, { depth: 0, close: null })
  return opening.fields['activate_target'] === true ? found.close : null
}

/** What moves when a message goes: each fragment it starts or ends, by the message its bound moves to. */
const fragmentsMoved = (content: StructureContent, message: StructureNode): string[] => {
  const order = messagesOf(content)
  const at = order.indexOf(message)
  return content.nodes.filter((node) => node.kind === 'grouping').flatMap((fragment) => operandsOf(fragment)
    .flatMap((operand) => {
      const guard = textOf(operand, 'guard')
      const name = `${String(fragment.fields['kind'])}${guard ? ` [${guard}]` : ''}`
      const starts = operand['start_message_id'] === message.id && operand['end_message_id'] !== message.id
      const ends = operand['end_message_id'] === message.id && operand['start_message_id'] !== message.id
      return [
        ...(starts && order[at + 1] ? [`${name} now starts at ${quoted(nameOf(order[at + 1]))}.`] : []),
        ...(ends && order[at - 1] ? [`${name} now ends at ${quoted(nameOf(order[at - 1]))}.`] : []),
      ]
    }))
}

/** *Delete message*: at once where nothing else changes, else counted first (SQ-28, CC-B10). */
export const messageDeletion = (session: CanvasSession, message: StructureNode): AddEntry => {
  const close = closingOf(session.content, message)
  const target = endOf(session.content, message.id, TO)
  const activation = message.fields['activate_target'] === true ? [`The activation of ${named(session.content,
    target)} it opens goes${close ? `; ${quoted(nameOf(close))} no longer closes anything, so its close flag is cleared`
    : ''}.`] : []
  const items = [...activation, ...fragmentsMoved(session.content, message)]
  const commands = [removePart(message.id), ...(close ? [editPart(close.id, { deactivate_source: null })] : [])]
  const label = typeof message.fields['label'] === 'string' && message.fields['label'] ? message.fields['label'] : ''
  const confirm: Confirmation = {
    title: `Delete message ${quoted(label || nameOf(message))}?`, lead: 'Deleting it changes what else is drawn:',
    items, remains: null, action: 'Delete', commands,
  }
  return { kind: MESSAGE, label: 'Delete message', key: 'Del', danger: true,
    commands: items.length ? [] : commands, ...(items.length ? { follow: { confirm } } : {}) }
}

/** An amber "open" tag where each lifeline with an activation still open at the end draws its stem's end (SQ-18). */
export const openNotices = (reading: PictureReading, session: CanvasSession): readonly CanvasNotice[] => {
  const open = openActivations(session.content, messagesOf(session.content).length)
  return [...open.entries()].filter(([, count]) => count > 0).flatMap(([lifeline]) => {
    const stem = reading.places.filter((place) => place.node === lifeline)[1]
    return stem ? [{ x: stem.box.x + stem.box.width, y: stem.box.y + stem.box.height - 16, tone: 'warn' as const,
      text: `open — closes on a message ${named(session.content, lifeline)} sends` }] : []
  })
}
