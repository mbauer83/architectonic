/**
 * Moving in the flow by dragging (AC-21, AC-26): a step dropped on another "+" is taken out of its plain chain — the
 * step before it then flows on to the step after it ("plain chain, joined") — and spliced into the flow that "+"
 * stands for, in the "+"'s own lane (OD-r2); a loose end's stub dropped on a step gives the loose end the flow it lost.
 * A step with arms, a join or an end of the flow does not move this way (as `Alt`+↑↓ does not, AC-29): its shape
 * would have to be chosen, and the drag says so.
 */
import type { StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { CanvasSession, CanvasStep } from '../../lib/structureCanvases'
import { ARMS, flowsFrom, groupingsOf, isStep, laneOf, moveToLane, named, nodeOf } from './activityContent'
import type { FlowPoint } from './activityPoints'
import { flow, plain } from './activityShift'

const quotedName = (session: CanvasSession, id: string): string => `‘${named(session, id)}’`
const lowered = (text: string): string => text.charAt(0).toLowerCase() + text.slice(1)

/** The flow `point` stands for, or null where the step is already next to it (nothing would change). */
const spliced = (session: CanvasSession, node: string, point: FlowPoint) => {
  const link = point.link === null ? null : session.content.links.find((one) => one.id === point.link) ?? null
  const from = link?.source ?? point.after
  if (from === null || from === node || link?.target === node || (point.link !== null && link === null)) return null
  return { link, from }
}

/** Moving `node` to the place in the flow `point` stands for: its commands and what it says, or why it cannot go. */
export const moveInFlow = (
  session: CanvasSession, node: string, point: FlowPoint, heading: string,
): CanvasStep | null => {
  const target = spliced(session, node, point)
  if (!target) return null
  const around = plain(session, node)
  const name = quotedName(session, node)
  if (!around) return { refused: `${name} has arms: only a step with one way in and one way on moves along the flow` }
  if (groupingsOf(session.content, node).length) {
    return { refused: `${name} is in a partition or region: take it out before moving it along the flow` }
  }
  const { link, from } = target
  const commands: readonly PartCommand[] = [
    ...[around.into, around.out, ...(link ? [link] : [])].map((one): PartCommand =>
      ({ op: 'diagram.part.disconnect', link: one.id })),
    flow(session, around.into, around.into.source, around.out.target),
    flow(session, link ?? around.into, from, node),
    ...(link ? [flow(session, around.out, node, link.target)] : []),
    ...(laneOf(session.content, node) === point.lane ? [] : [moveToLane(session, node, point.lane)]),
  ]
  return { commands, says: `${name} moves here, ${lowered(heading)}; where it left, `
    + `${quotedName(session, around.into.source)} flows on to ${quotedName(session, around.out.target)}` }
}

/** The arm a branching step grows back: a decision's missing then or else, another case, another branch. */
const lostArm = (session: CanvasSession, node: StructureNode | null): string | null => {
  const has = (connection: string): boolean => node !== null
    && flowsFrom(session.content, node.id).some((one) => one.connection === connection)
  switch (node?.kind) {
    case 'decision': return !has('step-then') ? 'step-then' : !has('step-else') ? 'step-else' : null
    case 'switch': return 'step-case'
    case 'fork': return 'step-fork-branch'
    default: return null
  }
}

/** The connection between two plain steps: an object flow where either is an object node. */
const plainFlow = (session: CanvasSession, source: string, target: string): string =>
  ([source, target].some((id) => nodeOf(session.content, id)?.kind === 'object_node') ? 'object-flow' : 'step-flow')

/**
 * The flow a loose end gains from a drop on `onto`: the arm a branching step lost, the way on of a step that has none,
 * else its way in — from a step that does not already flow on.
 */
export const reconnect = (session: CanvasSession, loose: string, onto: StructureNode): CanvasStep | null => {
  if (onto.id === loose || !isStep(onto)) return null
  const arm = lostArm(session, nodeOf(session.content, loose))
  const wayOn = arm !== null || !flowsFrom(session.content, loose).some((one) => !ARMS.includes(one.connection))
  const [source, target] = wayOn ? [loose, onto.id] : [onto.id, loose]
  if (!wayOn && (flowsFrom(session.content, source).length > 0
    || ['decision', 'switch', 'fork', 'end'].includes(onto.kind))) {
    return { refused: `${quotedName(session, onto.id)} already flows on: drop the loose end on a step that does not` }
  }
  return { commands: [{ op: 'diagram.part.connect', link: session.mint(`${source}-flow`),
    connection: arm ?? plainFlow(session, source, target), source, target }],
  says: `${quotedName(session, source)} flows on to ${quotedName(session, target)}` }
}
