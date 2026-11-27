/**
 * The sort chooser for a message between two lifelines (SQ-11, owner OD-chooser): synchronous call, asynchronous,
 * reply, create, destroy — the permitted ones first; a sort the declaration refuses at that time (a create after the
 * receiver already appears, a destroy with something after it, anything after a lifeline's destroy: occurrence
 * order, S7) collapsed at the bottom with its reason. A reply that answers no earlier call is permitted with advice
 * (A450); one that answers the receiver's call is preselected. A `return` (SQ-21) is offered where the sender has an
 * activation open, and refused "nothing to return from" where it has none: it has no ends of its own and closes the
 * sender's innermost activation. A self message is never a sort to choose (Q9).
 */
import type { Chooser, ChooserOption } from '../../../domain/canvasMenu'
import type { FieldChoice } from '../../../domain/canvasProperties'
import type { InsertionAt } from '../../../domain/canvasPicture'
import type { AddEntry } from '../../../domain/partCommands'
import type { CanvasSession } from '../../lib/structureCanvases'
import type { StructureContent, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import {
  FROM, MESSAGE, TO, createMessage, editPart, endOf, lifelinesOf, messagesOf, named, openActivations, positionOf,
  sortOf, touches,
} from './sequenceContent'

interface Sort { readonly sort: string; readonly label: string; readonly key: string }

const SORTS: readonly Sort[] = [
  { sort: 'sync', label: 'Synchronous call', key: 'S' },
  { sort: 'async', label: 'Asynchronous', key: 'A' },
  { sort: 'reply', label: 'Reply', key: 'R' },
  { sort: 'create', label: 'Create', key: 'C' },
  { sort: 'destroy', label: 'Destroy', key: 'D' },
  { sort: 'return', label: 'Return', key: 'T' },
]
export const RETURN = 'return'

/** A message between `from` and `to` placed at `position` among `others` (the messages it is not). */
interface Placement {
  readonly content: StructureContent
  readonly others: readonly StructureNode[]
  readonly position: number
  readonly from: string
  readonly to: string
}

const destroyedBefore = (place: Placement, lifeline: string): boolean => place.others.slice(0, place.position)
  .some((one) => sortOf(one) === 'destroy' && endOf(place.content, one.id, TO) === lifeline)

/** The last call from `to` to `from` before the position that no reply from `from` has answered yet. */
const waitingCall = (place: Placement): boolean => {
  const before = place.others.slice(0, place.position)
  const isCall = (one: StructureNode): boolean => ['sync', 'self'].includes(sortOf(one))
    && endOf(place.content, one.id, FROM) === place.to && endOf(place.content, one.id, TO) === place.from
  const lastCall = before.reduce((found, one, index) => (isCall(one) ? index : found), -1)
  return lastCall >= 0 && !before.slice(lastCall + 1).some((one) => sortOf(one) === 'reply'
    && endOf(place.content, one.id, FROM) === place.from && endOf(place.content, one.id, TO) === place.to)
}

const refusalOf = (place: Placement, sort: string): string | null => {
  const [from, to] = [named(place.content, place.from), named(place.content, place.to)]
  if (destroyedBefore(place, place.from)) return `${from} is destroyed above; nothing follows a destroy`
  if (destroyedBefore(place, place.to)) return `${to} is destroyed above; nothing follows a destroy`
  const earlier = place.others.slice(0, place.position).some((one) => touches(place.content, one.id, place.to))
  const later = place.others.slice(place.position).some((one) => touches(place.content, one.id, place.to))
  if (sort === 'create' && earlier) return `${to} already appears above; a create message comes first on its lifeline`
  if (sort === 'destroy' && later) return `${to} has messages below; nothing follows a destroy`
  if (sort === RETURN && (openActivations(place.content, place.position).get(place.from) ?? 0) === 0) {
    return `nothing to return from: ${from} has no open activation here`
  }
  return null
}

const adviceOf = (place: Placement, sort: string, answers: boolean): string | null => {
  if (sort === 'reply' && !answers) {
    return `answers no earlier call from ${named(place.content, place.to)} — A450 · advice`
  }
  if (sort === RETURN) return `returns to the caller and closes ${named(place.content, place.from)}’s activation`
  return null
}

/** The choices for a message from `from` to `to` at `position`, each making `make(sort)`. */
export const sortChooser = (
  content: StructureContent, ends: { readonly from: string; readonly to: string },
  at: { readonly position: number; readonly excluding: string | null; readonly current: string | null },
  make: (sort: string) => readonly PartCommand[],
): Chooser => {
  const others = messagesOf(content).filter((one) => one.id !== at.excluding)
  const place: Placement = { content, others, position: at.position, ...ends }
  const answers = waitingCall(place)
  const preselect = at.current ?? (answers ? 'reply' : 'sync')
  const options = SORTS.map(({ sort, label, key }): ChooserOption => {
    const refused = refusalOf(place, sort)
    return {
      label, key, refused, commands: refused === null ? make(sort) : [], preselected: sort === preselect,
      advice: adviceOf(place, sort, answers),
    }
  })
  const total = others.length + 1
  return {
    title: `${named(content, ends.from)} → ${named(content, ends.to)} · message ${at.position + 1} of ${total}`,
    options,
  }
}

/** "Message from X to…": the lifelines it may go to, each opening the sort chooser (SQ-11). */
export const messageTargets = (session: CanvasSession, from: string, at: InsertionAt | null): AddEntry[] =>
  lifelinesOf(session.content).filter((one) => one.id !== from).map((target): AddEntry => ({
    kind: MESSAGE, label: `To ${named(session.content, target.id)}`, commands: [],
    follow: { chooser: sortChooser(session.content, { from, to: target.id },
      { position: positionOf(session.content, at), excluding: null, current: null },
      (sort) => [createMessage(session, sort === RETURN ? { from: null, to: null } : { from, to: target.id },
        { arrow: sort }, at)]) },
  }))

/** Making a message a `return`: it keeps no ends of its own (the declaration's bounds for `return`). */
export const changeSort = (content: StructureContent, message: string, sort: string): readonly PartCommand[] => [
  editPart(message, { arrow: sort }),
  ...(sort === RETURN ? content.links.filter((link) => link.source === message)
    .map((link): PartCommand => ({ op: 'diagram.part.disconnect', link: link.id })) : []),
]

/** The sorts a message between two lifelines may be changed to, as the panel's Sort lists them (current first). */
export const sortChoices = (session: CanvasSession, message: StructureNode): readonly FieldChoice[] => {
  const from = endOf(session.content, message.id, FROM)
  const to = endOf(session.content, message.id, TO)
  if (from === null || to === null || from === to) return []
  const position = messagesOf(session.content).indexOf(message)
  const chooser = sortChooser(session.content, { from, to }, { position, excluding: message.id,
    current: sortOf(message) }, (sort) => changeSort(session.content, message.id, sort))
  return chooser.options.flatMap((option, index) => option.refused === null
    ? [{ value: SORTS[index].sort, label: option.label, commands: option.commands }] : [])
}

/**
 * Why a message may not be placed at `position` among the others, keeping its sort and its two lifelines: nothing
 * after a lifeline's destroy, a create first on its receiver, a destroy last (S6, S7); null where it may.
 */
export const placementRefusal = (
  content: StructureContent, message: StructureNode, position: number,
): string | null => {
  const from = endOf(content, message.id, FROM)
  const to = endOf(content, message.id, TO)
  if (from === null || to === null) return null
  const others = messagesOf(content).filter((one) => one.id !== message.id)
  return refusalOf({ content, others, position, from, to }, sortOf(message))
}
