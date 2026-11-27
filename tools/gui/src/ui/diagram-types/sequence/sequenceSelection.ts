/**
 * What the sequence canvas offers for a selection (SQ-10, SQ-20, SQ-22, SQ-27): several consecutive messages may be
 * grouped as a fragment, several neighbouring heads boxed; both take a note or a reference over the lifelines they
 * touch, and both may be deleted together. `N` on a message opens what may be added after it; a key that acts on a
 * selection says why where it does nothing ("Model Verifier has nothing open to close").
 *
 * Only what may be done is listed (OD-norefuse): a run of messages with a gap offers no *Group as*, heads that are
 * not neighbours no *Box lifelines*.
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { CanvasMenu, CanvasSession, CanvasWhere } from '../../lib/structureCanvases'
import {
  FROM, LIFELINE, MESSAGE, TO, createAnchored, endOf, lifelinesOf, messagesOf, named, openActivations, removePart,
  sortOf,
} from './sequenceContent'
import { groupEntries } from './sequenceNodeMenus'
import { nameOf } from './sequencePicture'
import { sequenceMenuAt } from './sequenceMenus'

const plural = (count: number, noun: string): string => `${count} ${noun}${count === 1 ? '' : 's'}`
const short = (text: string): string => (text.length > 18 ? `${text.slice(0, 17)}…` : text)

/** The selected nodes of one kind, in that kind's order; null where the selection holds another kind too. */
const allOf = (session: CanvasSession, ids: readonly string[], kind: string): readonly StructureNode[] | null => {
  const row = session.content.nodes.filter((node) => node.kind === kind)
  const chosen = row.filter((node) => ids.includes(node.id))
  return chosen.length === ids.length ? chosen : null
}

/** Whether the chosen ones stand next to each other in their row, nothing between. */
const consecutive = (row: readonly StructureNode[], chosen: readonly StructureNode[]): boolean => {
  const at = chosen.map((node) => row.indexOf(node))
  return Math.max(...at) - Math.min(...at) === chosen.length - 1
}

const deleteAll = (chosen: readonly StructureNode[], noun: string): AddEntry => ({
  kind: chosen[0]?.kind ?? MESSAGE, label: `Delete ${plural(chosen.length, noun)}`, key: 'Del', danger: true,
  commands: chosen.map((node) => removePart(node.id)),
})

const touched = (session: CanvasSession, messages: readonly StructureNode[]): string[] => {
  const ids = new Set(messages.flatMap((one) => [endOf(session.content, one.id, FROM), endOf(session.content, one.id,
    TO)]).filter((one): one is string => one !== null))
  return lifelinesOf(session.content).filter((one) => ids.has(one.id)).map((one) => one.id)
}

const overLifelines = (session: CanvasSession, lifelines: readonly string[], after: string | null): AddEntry[] => {
  if (!lifelines.length) return []
  const words = lifelines.length === 1 ? named(session.content, lifelines[0]) : plural(lifelines.length, 'lifeline')
  const at = after ? { after } : null
  return [
    { kind: 'note', label: `Note over ${words}`, commands: [createAnchored(session, 'note',
      { text: 'Note', placement: 'over', lifeline_ids: lifelines }, at)] },
    { kind: 'interaction_use', label: `${session.labelOf('interaction_use')} over ${words}…`,
      commands: [createAnchored(session, 'interaction_use', { label: 'Interaction', lifeline_ids: lifelines }, at)] },
  ]
}

const messagesMenu = (session: CanvasSession, chosen: readonly StructureNode[]): CanvasMenu => {
  const row = messagesOf(session.content)
  const run = consecutive(row, chosen)
  return {
    heading: `${plural(chosen.length, 'message')}: ${chosen.map((one) => short(nameOf(one))).join(' · ')}`,
    entries: [
      ...(run ? groupEntries(session, { start: chosen[0].id, end: chosen[chosen.length - 1].id }, 'Group as ') : []),
      ...overLifelines(session, touched(session, chosen), chosen[chosen.length - 1].id).slice(0, 1),
      deleteAll(chosen, 'message'),
    ],
  }
}

const boxEntry = (session: CanvasSession, chosen: readonly StructureNode[]): AddEntry => {
  const node = session.mint('participant_box')
  const command: PartCommand = { op: 'diagram.part.create', node, kind: 'participant_box',
    fields: { label: 'Box', first_lifeline_id: chosen[0].id, last_lifeline_id: chosen[chosen.length - 1].id } }
  return { kind: 'participant_box', label: `${session.labelOf('participant_box')} lifelines…`, names: node,
    commands: [command] }
}

const lifelinesMenu = (session: CanvasSession, chosen: readonly StructureNode[]): CanvasMenu => {
  const row = lifelinesOf(session.content)
  const going = messagesOf(session.content).filter((one) => chosen.some((head) =>
    endOf(session.content, one.id, FROM) === head.id || endOf(session.content, one.id, TO) === head.id))
  return {
    heading: plural(chosen.length, 'lifeline'),
    entries: [
      ...(consecutive(row, chosen) && session.structure.kinds.includes('participant_box')
        ? [boxEntry(session, chosen)] : []),
      ...overLifelines(session, chosen.map((one) => one.id), messagesOf(session.content).at(-1)?.id ?? null),
      { ...deleteAll(chosen, 'lifeline'), label: `Delete ${plural(chosen.length, 'lifeline')}…`, commands: [],
        follow: { confirm: {
          title: `Delete ${plural(chosen.length, 'lifeline')}`,
          lead: `${plural(going.length, 'message')} go with them — a message cannot have a missing end:`,
          items: going.map((one) => `${messagesOf(session.content).indexOf(one) + 1}. ${nameOf(one)}`),
          remains: null, action: `Delete ${plural(chosen.length, 'lifeline')} and ${plural(going.length, 'message')}`,
          commands: chosen.map((one) => removePart(one.id)),
        } } },
    ],
  }
}

/** The menu for several selected nodes: messages, heads, or a mix (then only deleting them together). */
export const sequenceSelectionMenu = (ids: readonly string[], session: CanvasSession): CanvasMenu | null => {
  if (ids.length < 2) return null
  const messages = allOf(session, ids, MESSAGE)
  if (messages) return messagesMenu(session, messages)
  const heads = allOf(session, ids, LIFELINE)
  if (heads) return lifelinesMenu(session, heads)
  const chosen = session.content.nodes.filter((node) => ids.includes(node.id))
  return { heading: plural(chosen.length, 'part'), entries: [deleteAll(chosen, 'part')] }
}

/** `N` at a node: on a message what may be added after it on its sender's stem; on a head, at the end of its stem. */
export const sequenceNewAt = (id: string, session: CanvasSession): CanvasMenu => {
  const node = session.content.nodes.find((one) => one.id === id)
  const last = messagesOf(session.content).at(-1)
  const message = node?.kind === MESSAGE ? node : null
  const lifeline = message ? endOf(session.content, message.id, FROM) ?? endOf(session.content, message.id, TO)
    : node?.kind === LIFELINE ? node.id : null
  const after = message ?? last ?? null
  const where: CanvasWhere = lifeline === null ? { place: null, point: null } : { place: null, point: {
    id: 'new', x: 0, y: 0, container: lifeline, at: after ? { after: after.id } : { index: 0 },
    heading: '' } }
  const menu = sequenceMenuAt(where, session)
  return { ...menu, heading: after ? `New after ‘${short(nameOf(after))}’` : `New on ${named(session.content,
    lifeline)}`, entries: menu.entries.filter((entry) => !entry.danger) }
}

/** Why `A` or `Shift`+`A` does nothing on the selected message (SQ-20). */
export const sequenceKeyRefusal = (key: string, ids: readonly string[], session: CanvasSession): string | null => {
  const message = ids.length === 1 ? messagesOf(session.content).find((one) => one.id === ids[0]) : undefined
  if (!message) return key === 'G' && ids.length > 1 ? 'a fragment covers consecutive messages' : null
  const source = endOf(session.content, message.id, FROM)
  const index = messagesOf(session.content).indexOf(message)
  if (key === '⇧A') {
    return (source && (openActivations(session.content, index).get(source) ?? 0) > 0) ? null
      : `${named(session.content, source)} has nothing open to close`
  }
  if (key === 'A') {
    return ['lost', 'return', 'destroy'].includes(sortOf(message))
      ? 'an activation opens on the message’s receiver' : null
  }
  return null
}
