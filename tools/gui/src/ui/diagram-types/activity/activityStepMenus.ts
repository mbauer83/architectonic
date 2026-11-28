/**
 * A step's menu (AC-12, AC-13, AC-14, AC-24): what may be added at it first — another arm of a decision, case of a
 * switch or branch of a fork, or a fork's branch removed; a decision made a switch; its name or a decision's strip
 * (`F2`); a note beside it, a step after it (`N`) — then what may be done to it: move it to another lane, delete it.
 * A new arm starts empty, going
 * straight to where the arms meet, so it shows its own "+".
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { InsertionPoint } from '../../../domain/canvasPicture'
import type { StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { CanvasMenu, CanvasSession } from '../../lib/structureCanvases'
import {
  ARMS, LANE, NOTE, flowsFrom, groupingsOf, laneOf, lanesOf, moveToLane, named, nameOf, quoted,
} from './activityContent'
import { flowMenu, noteEntry } from './activityFlowMenu'
import { pointId } from './activityPoints'
import { deletionEntry } from './activityDeletion'
import { switchFrom } from './activityConversion'
import { connectEntry } from './activityConnect'

/** The arm each branching kind grows, and what the menu calls a new one. */
const GROWS: Readonly<Record<string, { readonly connection: string; readonly label: string
  readonly fields: Readonly<Record<string, unknown>> }>> = {
  decision: { connection: 'step-elseif', label: 'Add branch (else if)', fields: { condition: '', label: '' } },
  switch: { connection: 'step-case', label: '+ case', fields: { label: '' } },
  fork: { connection: 'step-fork-branch', label: '+ branch', fields: {} },
}

/** Where a branching step's arms meet: the target two of them share, else its last arm's target. */
export const meetingOf = (session: CanvasSession, node: string): string | null => {
  const targets = session.content.links.filter((link) => link.source === node && ARMS.includes(link.connection))
    .map((link) => link.target)
  return targets.find((target) => targets.filter((one) => one === target).length > 1) ?? targets.at(-1) ?? null
}

export const growEntry = (session: CanvasSession, node: StructureNode): AddEntry[] => {
  const grows = GROWS[node.kind]
  const meeting = meetingOf(session, node.id)
  if (!grows || !meeting) return []
  const link = session.mint(`${node.id}-${grows.connection}`)
  const connect: PartCommand = { op: 'diagram.part.connect', link, connection: grows.connection, source: node.id,
    target: meeting, fields: grows.fields }
  return [{ kind: node.kind, label: grows.label, commands: [connect] }]
}

/** "Insert after ▸" (`N`): the menu of the "+" right after the step, as a further menu. */
export const afterPoint = (session: CanvasSession, node: StructureNode): InsertionPoint | null => {
  const lane = laneOf(session.content, node.id)
  const flows = flowsFrom(session.content, node.id)
  if (!lane || node.kind === 'end' || flows.some((link) => ARMS.includes(link.connection))) return null
  const link = flows[0] ?? null
  const joins = groupingsOf(session.content, node.id)
    .filter((group) => link === null || groupingsOf(session.content, link.target).includes(group))
  return { id: pointId({ link: link?.id ?? null, after: link ? null : node.id, lane, joins }), x: 0, y: 0,
    container: lane, at: { after: node.id }, heading: `In ${named(session, lane)}, after ${quoted(nameOf(node))}` }
}

const insertAfter = (session: CanvasSession, node: StructureNode): AddEntry[] => {
  const point = afterPoint(session, node)
  return point ? [{ kind: 'action', label: 'Insert after', key: 'N', commands: [],
    follow: { menu: flowMenu(session, point) } }] : []
}

const moveEntry = (session: CanvasSession, node: StructureNode): AddEntry[] => {
  const here = laneOf(session.content, node.id)
  const others = lanesOf(session.content).filter((lane) => lane.id !== here)
  return others.length ? [{ kind: LANE, label: `Move to ${session.labelOf(LANE).toLowerCase()}`, commands: [],
    follow: { menu: { heading: `Move ${quoted(nameOf(node, session))} to`, entries: others.map((lane) => ({
      kind: LANE, label: nameOf(lane), commands: [moveToLane(session, node.id, lane.id)] })) } } }] : []
}

const notes = (session: CanvasSession, node: StructureNode): AddEntry[] =>
  session.structure.kinds.includes(NOTE) && !session.content.links.some((link) => link.target === node.id
    && link.connection === 'step-note-of')
    ? [noteEntry(session, node, 'right'), noteEntry(session, node, 'left')] : []

/** "Make it a switch" (AC-12): the decision's question asked once, an arm per case. */
const switchEntry = (session: CanvasSession, node: StructureNode): AddEntry[] =>
  node.kind === 'decision' && session.structure.kinds.includes('switch')
    ? [{ kind: 'switch', label: 'Make it a switch', commands: switchFrom(session, node) }] : []

/** `F2` as an entry (AC-12, AC-24): a decision's condition and arm labels in their strip, any other step's name. */
const renameEntry = (node: StructureNode): AddEntry[] => ['fork', 'end'].includes(node.kind) ? []
  : [{ kind: node.kind, label: node.kind === 'decision' ? 'Edit condition and labels' : 'Rename', key: 'F2',
    commands: [], names: node.id }]

/**
 * "Remove a branch" on a fork (AC-14): an empty branch goes at once; a fork keeps at least two branches (A10), so with
 * two the entry says so and offers removing the fork instead (OD-refused-drop: the alternative in the fork's menu).
 */
const branchRemoval = (session: CanvasSession, node: StructureNode): AddEntry[] => {
  if (node.kind !== 'fork') return []
  const branches = flowsFrom(session.content, node.id).filter((link) => link.connection === 'step-fork-branch')
  const empty = branches.find((link) => link.target === meetingOf(session, node.id))
  if (branches.length > 2) {
    return empty ? [{ kind: node.kind, label: 'Remove an empty branch', commands: [
      { op: 'diagram.part.disconnect', link: empty.id }] }] : []
  }
  return [{ kind: node.kind, label: 'Remove a branch…', commands: [], follow: { menu: {
    heading: 'A fork keeps at least two branches (A10)',
    entries: [{ ...deletionEntry(session, node), label: `Remove the ${session.labelOf(node.kind).toLowerCase()} `
      + 'instead' }],
  } } }]
}

export const stepMenu = (session: CanvasSession, node: StructureNode): CanvasMenu => ({
  heading: named(session, node.id),
  entries: [
    ...growEntry(session, node),
    ...branchRemoval(session, node),
    ...switchEntry(session, node),
    ...renameEntry(node),
    ...notes(session, node),
    ...connectEntry(session, node),
    ...insertAfter(session, node),
    ...moveEntry(session, node),
    deletionEntry(session, node),
  ],
})
