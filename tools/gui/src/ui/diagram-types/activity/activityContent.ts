/**
 * Reading an activity diagram's own content for its canvas, and the part commands its menus propose (canvas stage
 * 4c): lanes in array order (left to right), each node's lane, the flows between steps, the groupings a step is in,
 * and the inserts a "+" on a flow makes — a step spliced into that flow, in the "+"'s own lane (owner OD-r2). The
 * rules those commands must keep are the declaration's; the server applies them (`parts/preview`, Save) and refuses
 * what breaks one.
 */
import type { CanvasSession } from '../../lib/structureCanvases'
import type { StructureContent, StructureLink, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand, PartEnd } from '../../../ports/diagramWriteBodies'

export const LANE = 'swimlane'
export const IN_LANE = 'step-in-lane'
export const NOTE = 'note'
export const PARTITION = 'partition'
export const REGION = 'interruptible_region'
/** The connections control (or an object) passes along, from a step to the next. */
export const FLOWS: readonly string[] = ['step-flow', 'object-flow', 'step-then', 'step-elseif', 'step-else',
  'step-case', 'step-fork-branch']
/** The flows that are a branching node's arms, not its way on. */
export const ARMS: readonly string[] = ['step-then', 'step-elseif', 'step-else', 'step-case', 'step-fork-branch']
/** The kinds a step may be inserted as, in the order a menu offers them. */
export const STEP_KINDS: readonly string[] = ['action', 'decision', 'switch', 'fork', 'object_node', 'end']
/** What each grouping names its steps by. */
export const MEMBERSHIP: Readonly<Record<string, string>> = { partition: 'step-contains',
  interruptible_region: 'region-contains' }

export const lanesOf = (content: StructureContent): readonly StructureNode[] =>
  content.nodes.filter((node) => node.kind === LANE)
export const nodeOf = (content: StructureContent, id: string | null): StructureNode | null =>
  (id === null ? null : content.nodes.find((one) => one.id === id) ?? null)
export const laneOf = (content: StructureContent, node: string): string | null =>
  content.links.find((link) => link.source === node && link.connection === IN_LANE)?.target ?? null
export const stepsIn = (content: StructureContent, lane: string): readonly StructureNode[] =>
  content.nodes.filter((node) => laneOf(content, node.id) === lane)
export const isStep = (node: StructureNode): boolean => STEP_KINDS.includes(node.kind)
export const stepsOf = (content: StructureContent): readonly StructureNode[] => content.nodes.filter(isStep)
export const flowsFrom = (content: StructureContent, node: string): readonly StructureLink[] =>
  content.links.filter((link) => link.source === node && FLOWS.includes(link.connection))
export const flowsInto = (content: StructureContent, node: string): readonly StructureLink[] =>
  content.links.filter((link) => link.target === node && FLOWS.includes(link.connection))
/** The groupings (partitions, regions) a step is in. */
export const groupingsOf = (content: StructureContent, node: string): readonly string[] =>
  content.links.filter((link) => link.target === node && Object.values(MEMBERSHIP).includes(link.connection))
    .map((link) => link.source)
export const membersOf = (content: StructureContent, grouping: string): readonly string[] =>
  content.links.filter((link) => link.source === grouping && Object.values(MEMBERSHIP).includes(link.connection))
    .map((link) => link.target)

/** A node's words: what it is called, asked, or says; else its kind's label. */
export const nameOf = (node: StructureNode, session?: CanvasSession): string => {
  const said = ['label', 'condition', 'expression', 'text'].map((field) => node.fields[field])
    .find((value) => typeof value === 'string' && value.trim() !== '')
  return typeof said === 'string' ? said : session ? session.labelOf(node.kind) : node.id
}
export const named = (session: CanvasSession, id: string | null): string => {
  const node = nodeOf(session.content, id)
  return node ? nameOf(node, session) : '…'
}
export const quoted = (text: string): string => `‘${text.length > 24 ? `${text.slice(0, 23)}…` : text}’`

/** "Lane 3" — the first free one (lanes are unique by label); what the field holds when it is named in place. */
export const freshLaneLabel = (session: CanvasSession, offset = 0): string => {
  const taken = new Set(lanesOf(session.content).map((lane) => nameOf(lane)))
  const noun = session.labelOf(LANE)
  const free = (n: number): number => (taken.has(`${noun} ${n}`) ? free(n + 1) : n)
  return `${noun} ${free(lanesOf(session.content).length + 1) + offset}`
}

export const createLane = (session: CanvasSession, index: number, offset = 0): PartCommand => ({
  op: 'diagram.part.create', node: session.mint(LANE), kind: LANE, at: { index },
  fields: { label: freshLaneLabel(session, offset) },
})

/** The fields a new node of `kind` starts with: nothing invented — an empty name is marked until it is given. */
const FIELDS: Readonly<Record<string, Readonly<Record<string, unknown>>>> = {
  action: { label: '' }, decision: { condition: '', then_label: '', else_label: '' }, switch: { expression: '' },
  object_node: { label: '' }, end: { end_kind: 'stop' }, fork: {},
}

/** Where a new step goes: in a lane, after a flow's source (splicing `link`), or after a step that ends a chain. */
export interface InsertPlace {
  readonly lane: string
  readonly link: StructureLink | null
  readonly after: string | null
  /** The groupings the new step joins (inserted inside a partition, between two of its steps or at its end). */
  readonly groupings: readonly string[]
}

const end = (connection: string, node: string, link: string, direction: 'in' | 'out' = 'out'): PartEnd =>
  ({ connection, node, link, direction })

/** How the new node flows on to where the spliced flow went: a decision's two empty arms, a fork's two branches. */
const onward = (kind: string, node: string, target: string): readonly PartEnd[] => {
  switch (kind) {
    case 'decision': return [end('step-then', target, `${node}-then`), end('step-else', target, `${node}-else`)]
    case 'switch': return [end('step-case', target, `${node}-case1`), end('step-case', target, `${node}-case2`)]
    case 'fork': return [end('step-fork-branch', target, `${node}-b1`), end('step-fork-branch', target, `${node}-b2`)]
    case 'object_node': return [end('object-flow', target, `${node}-out`)]
    case 'end': return []
    default: return [end('step-flow', target, `${node}-out`)]
  }
}

/** The connection a new node is reached by from `source`: an object flow into or out of an object node. */
const inward = (session: CanvasSession, kind: string, connection: string | null, source: string): string => {
  const objectEnd = kind === 'object_node' || nodeOf(session.content, source)?.kind === 'object_node'
  return objectEnd ? 'object-flow' : connection ?? 'step-flow'
}

/**
 * Inserting a node of `kind` at `place`: the old flow disconnected first — a step has one way on, so a second flow
 * out of its source would be refused — then the node created in its lane, spliced into the flow. The create comes last
 * in the step, but it is what the step is named after.
 */
export const insertStep = (
  session: CanvasSession, kind: string, place: InsertPlace,
  fields: Readonly<Record<string, unknown>> = FIELDS[kind] ?? {},
): readonly PartCommand[] => {
  const node = session.mint(kind)
  const source = place.link?.source ?? place.after
  const ends: PartEnd[] = [
    end(IN_LANE, place.lane, `${node}-lane`),
    ...(source ? [end(inward(session, kind, place.link?.connection ?? null, source), source, `${node}-in`, 'in')]
      : []),
    ...(place.link ? onward(kind, node, place.link.target) : []),
    ...place.groupings.map((grouping, index) => end(MEMBERSHIP[nodeOf(session.content, grouping)?.kind ?? '']
      ?? 'step-contains', grouping, `${node}-in-${index}`, 'in')),
  ]
  return [
    ...(place.link ? [{ op: 'diagram.part.disconnect', link: place.link.id } as const] : []),
    { op: 'diagram.part.create', node, kind, fields, ends },
  ]
}

/** A step created in a lane with no flow (the first step, or an object node on empty lane space, AC-16). */
export const placeStep = (session: CanvasSession, kind: string, lane: string): readonly PartCommand[] =>
  insertStep(session, kind, { lane, link: null, after: null, groupings: [] })

export const createNote = (session: CanvasSession, step: string, side: 'left' | 'right'): PartCommand => {
  const node = session.mint(NOTE)
  return { op: 'diagram.part.create', node, kind: NOTE, fields: { text: '', side },
    ends: [end('step-note-of', step, `${node}-of`)] }
}

export const editPart = (node: string, fields: Readonly<Record<string, unknown>>): PartCommand =>
  ({ op: 'diagram.part.edit', node, fields })
export const removePart = (node: string): PartCommand => ({ op: 'diagram.part.remove', node })
export const moveToLane = (session: CanvasSession, node: string, lane: string): PartCommand =>
  ({ op: 'diagram.part.move', node, ends: [end(IN_LANE, lane, session.mint(`${node}-lane`))] })
