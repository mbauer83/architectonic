/**
 * A lane's menus (AC-6, AC-16, AC-28): on its header, a lane to either side and Delete; in its band, the first step
 * where the diagram has none yet, an object node placed unconnected (AC-16: marked until a flow reaches it), and a lane
 * to either side. A new lane is named in place.
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureNode } from '../../../domain/structureOffers'
import type { CanvasMenu, CanvasSession } from '../../lib/structureCanvases'
import { LANE, createLane, lanesOf, named, placeStep, stepsOf } from './activityContent'
import { deletionEntry } from './activityDeletion'

/** A place no taller than this is a lane's header; its band is the full height. */
export const laneHeaderHeight = 40

const created = (commands: readonly { readonly op: string; readonly node?: string }[]): { names?: string } => {
  const first = commands[0]
  return first?.op === 'diagram.part.create' && first.node ? { names: first.node } : {}
}

const laneEntry = (session: CanvasSession, label: string, index: number): AddEntry => {
  const lane = createLane(session, index)
  return { kind: LANE, label, commands: [lane], ...created([lane]) }
}

const sides = (session: CanvasSession, lane: StructureNode, phrase: (side: string) => string): AddEntry[] => {
  const index = lanesOf(session.content).indexOf(lane)
  return [laneEntry(session, phrase('left'), index), laneEntry(session, phrase('right'), index + 1)]
}

const placed = (session: CanvasSession, kind: string, lane: string, label: string): AddEntry[] => {
  if (!session.structure.kinds.includes(kind)) return []
  const commands = placeStep(session, kind, lane)
  return [{ kind, label, commands, ...created(commands) }]
}

export const laneMenu = (session: CanvasSession, lane: StructureNode, header: boolean): CanvasMenu => {
  const name = named(session, lane.id)
  const noun = session.labelOf(LANE)
  if (header) {
    return { heading: name, entries: [
      ...sides(session, lane, (side) => `Add ${noun.toLowerCase()} to the ${side}`),
      deletionEntry(session, lane),
    ] }
  }
  const first = stepsOf(session.content).length === 0
  return { heading: `In ${name}`, entries: [
    ...(first ? ['action', 'decision', 'fork'].flatMap((kind) =>
      placed(session, kind, lane.id, `${session.labelOf(kind)} here — the first step`)) : []),
    ...placed(session, 'object_node', lane.id, `${session.labelOf('object_node')} here, not yet on a flow`),
    ...sides(session, lane, (side) => `${noun} to the ${side} of ${name}`),
  ] }
}
