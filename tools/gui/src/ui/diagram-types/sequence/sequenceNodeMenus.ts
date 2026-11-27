/**
 * The menus on a sequence diagram's own nodes (SQ-4, SQ-28): on a head, what may be added beside it and done to it;
 * on a message, its activation, its sort, a fragment around it, a note over it, a message after it, its deletion.
 * Activation entries appear only where they match something (SQ-4): "Activate ‹target›" where the message has a
 * receiver and opens nothing yet, "Close ‹sender›'s activation" where the sender has one open.
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { Confirmation } from '../../../domain/canvasMenu'
import type { StructureNode } from '../../../domain/structureOffers'
import type { CanvasMenu, CanvasSession } from '../../lib/structureCanvases'
import {
  FROM, LIFELINE, MESSAGE, TO, createAnchored, createLifeline, editPart, endOf, lifelinesOf, messageWords,
  messagesOf, named, openActivations, removePart, sortOf, touches,
} from './sequenceContent'
import { messageTargets, sortChooser } from './sequenceSorts'

/** UML's interaction operators, as the declaration names them: the common ones first, the rest under "More". */
const OPERATORS = ['alt', 'opt', 'loop', 'par', 'break', 'critical', 'group'] as const
const MORE_OPERATORS = ['seq', 'strict', 'neg', 'assert', 'ignore', 'consider'] as const

const plural = (count: number, noun: string): string => `${count} ${noun}${count === 1 ? '' : 's'}`

/** Deleting a lifeline takes every message at either end of it: counted first (CC-B10, SQ-28). */
const lifelineDeletion = (session: CanvasSession, lifeline: StructureNode): AddEntry => {
  const name = named(session.content, lifeline.id)
  const going = messagesOf(session.content).filter((one) => touches(session.content, one.id, lifeline.id))
  const commands = [removePart(lifeline.id)]
  const confirm: Confirmation = {
    title: `Delete ${name}`,
    lead: `${plural(going.length, 'message')} go${going.length === 1 ? 'es' : ''} with it — a message cannot have `
      + 'a missing end:',
    items: going.map((one) => `${messagesOf(session.content).indexOf(one) + 1}. ${messageWords(session.content, one)}`),
    remains: lifelinesOf(session.content).length > 1 ? 'Every other lifeline and its messages stay.' : null,
    action: `Delete ${session.labelOf(LIFELINE).toLowerCase()} and ${plural(going.length, 'message')}`,
    commands,
  }
  return { kind: LIFELINE, label: `Delete ${name}…`, key: 'Del', danger: true, commands: going.length ? [] : commands,
    ...(going.length ? { follow: { confirm } } : {}) }
}

export const headMenu = (session: CanvasSession, lifeline: StructureNode): CanvasMenu => {
  const name = named(session.content, lifeline.id)
  const index = lifelinesOf(session.content).indexOf(lifeline)
  return {
    heading: name,
    entries: [
      { kind: LIFELINE, label: `${session.labelOf(LIFELINE)} to the left of ${name}`,
        commands: [createLifeline(session, index, null)] },
      { kind: LIFELINE, label: `${session.labelOf(LIFELINE)} to the right of ${name}`,
        commands: [createLifeline(session, index + 1, null)] },
      lifelineDeletion(session, lifeline),
    ],
  }
}

const groupEntry = (session: CanvasSession, message: StructureNode, kind: string): AddEntry => ({
  kind: 'grouping', label: kind, commands: [{
    op: 'diagram.part.create', node: session.mint('grouping'), kind: 'grouping',
    fields: { kind, operands: [{ guard: '', start_message_id: message.id, end_message_id: message.id }] },
  }],
})

const activationEntries = (session: CanvasSession, message: StructureNode, index: number): AddEntry[] => {
  const target = endOf(session.content, message.id, TO)
  const source = endOf(session.content, message.id, FROM)
  const sort = sortOf(message)
  const opens = target !== null && !['lost', 'return', 'destroy'].includes(sort)
    && message.fields['activate_target'] !== true
  const open = source !== null && (openActivations(session.content, index).get(source) ?? 0) > 0
    && message.fields['deactivate_source'] !== true
  return [
    ...(opens ? [{ kind: MESSAGE, label: `Activate ${named(session.content, target)}`, key: 'A',
      commands: [editPart(message.id, { activate_target: true })] }] : []),
    ...(open ? [{ kind: MESSAGE, label: `Close ${named(session.content, source)}’s activation`, key: '⇧A',
      commands: [editPart(message.id, { deactivate_source: true })] }] : []),
  ]
}

const sortEntry = (session: CanvasSession, message: StructureNode, index: number): AddEntry[] => {
  const from = endOf(session.content, message.id, FROM)
  const to = endOf(session.content, message.id, TO)
  if (from === null || to === null || from === to) return []
  return [{ kind: MESSAGE, label: 'Change sort ▸', commands: [], follow: { chooser: sortChooser(session.content,
    { from, to }, { position: index, excluding: message.id, current: sortOf(message) },
    (sort) => [editPart(message.id, { arrow: sort })]) } }]
}

export const messageMenu = (session: CanvasSession, message: StructureNode, index: number): CanvasMenu => {
  const label = typeof message.fields['label'] === 'string' ? message.fields['label'] : ''
  const from = endOf(session.content, message.id, FROM)
  const to = endOf(session.content, message.id, TO)
  const over = [...new Set([from, to].filter((one): one is string => one !== null))]
  const after = { after: message.id }
  return {
    heading: `Message ${index + 1}${label ? ` ‘${label}’` : ''}`,
    entries: [
      ...activationEntries(session, message, index),
      ...sortEntry(session, message, index),
      { kind: 'grouping', label: 'Group as…', key: 'G', commands: [], follow: { menu: { heading: 'Group as',
        entries: [...OPERATORS.map((kind) => groupEntry(session, message, kind)), { kind: 'grouping',
          label: 'More operators ▸', commands: [], follow: { menu: { heading: 'More operators',
            entries: MORE_OPERATORS.map((kind) => groupEntry(session, message, kind)) } } }] } } },
      ...(over.length ? [{ kind: 'note', label: `Note over ${over.map((one) => named(session.content, one))
        .join(', ')}`, commands: [createAnchored(session, 'note', { text: 'Note', placement: 'over',
        lifeline_ids: over }, after)] }] : []),
      ...(from ? [{ kind: MESSAGE, label: 'New message after this…', key: 'C', commands: [],
        follow: { menu: { heading: `${named(session.content, from)} to…`,
          entries: messageTargets(session, from, after) } } }] : []),
      { kind: MESSAGE, label: 'Delete message', key: 'Del', danger: true, commands: [removePart(message.id)] },
    ],
  }
}
