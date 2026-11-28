/**
 * What a sequence canvas offers at a place (sketch 02, SQ-1 … SQ-6, SQ-25): on empty paper, between two heads, on a
 * stem between two messages, on a head, on a message. Only what may be done there is listed (OD-norefuse); a
 * prerequisite missing is offered together with the thing asked for, as one step (CC-B4).
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { InsertionPoint } from '../../../domain/canvasPicture'
import { paletteOffer } from '../../../domain/structureOffers'
import type { StructureNode } from '../../../domain/structureOffers'
import type { CanvasMenu, CanvasSession, CanvasWhere } from '../../lib/structureCanvases'
import {
  LIFELINE, MESSAGE, createAnchored, createLifeline, createMessage, lifelinesOf, messagesOf, named,
} from './sequenceContent'
import { headMenu, messageMenu } from './sequenceNodeMenus'
import { annotationMenu, fragmentMenu } from './sequenceFragmentMenus'
import { REFERENCE, aroundLifeline, referenceEntry } from './sequenceReferences'
import { messageTargets } from './sequenceSorts'
import { nameOf } from './sequencePicture'

/** The kinds drawn around lifelines whose menu is the annotation's: what it refers to, if anything, and Delete. */
const ANNOTATIONS: readonly string[] = ['note', 'interaction_use', 'participant_box']

const offered = (session: CanvasSession, kind: string): boolean =>
  session.structure.kinds.includes(kind) && paletteOffer(session.content, session.structure, kind).offered

const lifelineEntries = (session: CanvasSession, index: number, words: (noun: string) => string): AddEntry[] =>
  !offered(session, LIFELINE) ? [] : [
    { kind: LIFELINE, label: words(session.labelOf(LIFELINE)), key: 'L',
      commands: [createLifeline(session, index, null)] },
    { kind: LIFELINE, label: words('Actor'), commands: [createLifeline(session, index, 'actor')] },
  ]

/** "Note over…" (SQ-25): the lifelines to cover chosen, the stem's own checked to begin with. */
const noteOver = (session: CanvasSession, lifeline: string, at: InsertionPoint['at']): AddEntry => ({
  kind: 'note', label: 'Note over…', commands: [], follow: { cover: {
    title: 'Note over', partsLabel: 'Over', make: (lifelines) => [createAnchored(session, 'note',
      { text: 'Note', placement: 'over', lifeline_ids: [...lifelines] }, at)],
    parts: lifelinesOf(session.content).map((one) => ({ id: one.id, label: nameOf(one),
      checked: one.id === lifeline })),
  } },
})

const capitalised = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1)

/** On a stem, between two messages: what may happen on that lifeline at that time (SQ-3, SQ-5, SQ-25). */
const stemMenu = (session: CanvasSession, point: InsertionPoint, lifeline: StructureNode): AddEntry[] => {
  const name = named(session.content, lifeline.id)
  const at = point.at
  const index = lifelinesOf(session.content).indexOf(lifeline)
  const one = lifelinesOf(session.content).length === 1
  const message = offered(session, MESSAGE)
  const anchored = (kind: string, label: string, fields: Readonly<Record<string, unknown>>): AddEntry[] =>
    offered(session, kind) ? [{ kind, label, commands: [createAnchored(session, kind, fields, at)] }] : []
  const toTheRight = createLifeline(session, index + 1, null)
  return [
    ...(message && !one ? [{ kind: MESSAGE, label: `Message from ${name} to…`, key: 'C', commands: [],
      follow: { menu: { heading: `${name} to…`, entries: messageTargets(session, lifeline.id, at) } } }] : []),
    ...(message ? [
      { kind: MESSAGE, label: 'Self message', commands: [createMessage(session, { from: lifeline.id, to: lifeline.id },
        { arrow: 'self' }, at)] },
      { kind: MESSAGE, label: 'Lost message', commands: [createMessage(session, { from: lifeline.id, to: null },
        { arrow: 'lost' }, at)] },
      { kind: MESSAGE, label: 'Found message', commands: [createMessage(session, { from: null, to: lifeline.id },
        { arrow: 'found' }, at)] },
    ] : []),
    ...anchored('note', `Note right of ${name}`, { text: 'Note', placement: 'right_of', lifeline_ids: [lifeline.id] }),
    ...anchored('note', `Note left of ${name}`, { text: 'Note', placement: 'left_of', lifeline_ids: [lifeline.id] }),
    ...(offered(session, 'note') && !one ? [noteOver(session, lifeline.id, at)] : []),
    ...(offered(session, REFERENCE) ? [referenceEntry(session,
      `${capitalised(session.labelOf(REFERENCE))} over…`, aroundLifeline(session, index), at)] : []),
    ...(at && 'after' in at ? [
      ...anchored('divider', `${session.labelOf('divider')} here`, { label: 'Phase' }),
      ...anchored('delay', `${session.labelOf('delay')} here`, {}),
    ] : []),
    ...lifelineEntries(session, index + 1, (noun) => `${noun} to the right of ${name}`).slice(0, 1),
    ...(one && message ? [{
      kind: LIFELINE, label: `${session.labelOf(LIFELINE)} to the right, with a message to it`,
      commands: toTheRight.op === 'diagram.part.create' ? [toTheRight,
        createMessage(session, { from: lifeline.id, to: toTheRight.node }, { arrow: 'sync' }, at)] : [],
    }] : []),
  ]
}

const headGapMenu = (session: CanvasSession, point: InsertionPoint): AddEntry[] => {
  const index = point.at && 'index' in point.at ? point.at.index : lifelinesOf(session.content).length
  const total = lifelinesOf(session.content).length + 1
  return [
    ...lifelineEntries(session, index, (noun) => `${noun} here`).map((entry, order) =>
      (order === 0 ? { ...entry, label: `${entry.label} (position ${index + 1} of ${total})` } : entry)),
    ...(offered(session, LIFELINE)
      ? [{ kind: LIFELINE, label: 'Database here', commands: [createLifeline(session, index, 'database')] }] : []),
  ]
}

/** An entry that creates a lifeline names it in place once it is drawn (SQ-2). */
const namedInPlace = (entry: AddEntry): AddEntry => {
  const first = entry.commands[0]
  return first?.op === 'diagram.part.create' && first.kind === LIFELINE ? { ...entry, names: first.node } : entry
}

/** The menu at a place of a sequence picture. */
export const sequenceMenuAt = (where: CanvasWhere, session: CanvasSession): CanvasMenu => {
  const menu = menuAt(where, session)
  return { ...menu, entries: menu.entries.map(namedInPlace) }
}

const menuAt = (where: CanvasWhere, session: CanvasSession): CanvasMenu => {
  const { point, place } = where
  const container = point?.container ?? null
  const lifeline = container === null ? null : session.content.nodes.find((node) => node.id === container) ?? null
  if (point && lifeline) return { heading: point.heading, entries: stemMenu(session, point, lifeline) }
  if (point) return { heading: point.heading, entries: headGapMenu(session, point) }
  const node = place ? session.content.nodes.find((one) => one.id === place.node) ?? null : null
  if (node?.kind === MESSAGE) {
    const index = messagesOf(session.content).indexOf(node)
    return messageMenu(session, node, index)
  }
  if (node?.kind === LIFELINE) return headMenu(session, node)
  if (node?.kind === 'grouping') return fragmentMenu(session, node)
  if (node && ANNOTATIONS.includes(node.kind)) return annotationMenu(session, node)
  const count = lifelinesOf(session.content).length
  return { heading: 'Here', entries: lifelineEntries(session, count, (noun) => `${noun} here`) }
}
