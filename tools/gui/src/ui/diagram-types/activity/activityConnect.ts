/**
 * "Connect to…" (`C`) on a step (AC-24, AC-18, AC-26): the steps it may flow to, listed by name. A step with no way
 * on is connected at once — how a loose end a deletion left is reconnected. A step that already flows on has one way
 * on (A6), so choosing a target asks which is meant: replace its flow with one to the target, or add a decision here
 * whose arms go to both, named in place in its strip. A branching step grows arms from its own menu instead, and an
 * end has no way on.
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureLink, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { CanvasSession } from '../../lib/structureCanvases'
import { ARMS, flowsFrom, insertStep, isStep, laneOf, nameOf, quoted, stepsOf } from './activityContent'

const BRANCHING = new Set(['decision', 'switch', 'fork', 'end'])

/** The flow from `source` to `target`: an object flow where either end is an object node. */
const connect = (session: CanvasSession, source: StructureNode, target: StructureNode): PartCommand => ({
  op: 'diagram.part.connect', link: session.mint(`${source.id}-flow`), source: source.id, target: target.id,
  connection: source.kind === 'object_node' || target.kind === 'object_node' ? 'object-flow' : 'step-flow',
})

/** For a step that already flows on: replace that flow, or put a decision between whose arms go to both. */
const either = (
  session: CanvasSession, source: StructureNode, flow: StructureLink, target: StructureNode,
): AddEntry => {
  const lane = laneOf(session.content, source.id) ?? ''
  const decided = insertStep(session, 'decision', { lane, link: flow, after: null, groupings: [] })
  const decision = decided.find((one) => one.op === 'diagram.part.create')
  const elsewhere = decision?.op === 'diagram.part.create' ? {
    ...decision, ends: (decision.ends ?? []).map((end) => (end.connection === 'step-else' ? { ...end, node: target.id }
      : end)) } : null
  const name = quoted(nameOf(target, session))
  return { kind: 'action', label: name, commands: [], follow: { menu: {
    heading: `${quoted(nameOf(source, session))} already flows on`,
    entries: [
      { kind: 'action', label: `Replace: flow to ${name} instead`, commands: [
        { op: 'diagram.part.disconnect', link: flow.id }, connect(session, source, target)] },
      ...(elsewhere && session.structure.kinds.includes('decision') ? [{ kind: 'decision', label: 'Add a decision here',
        commands: [...decided.filter((one) => one !== decision), elsewhere], names: elsewhere.node }] : []),
    ],
  } } }
}

export const connectEntry = (session: CanvasSession, node: StructureNode): AddEntry[] => {
  if (BRANCHING.has(node.kind) || !isStep(node)) return []
  const flows = flowsFrom(session.content, node.id).filter((link) => !ARMS.includes(link.connection))
  const targets = stepsOf(session.content).filter((one) => one.id !== node.id
    && !flows.some((link) => link.target === one.id))
  if (!targets.length) return []
  return [{ kind: 'action', label: 'Connect to', key: 'C', commands: [], follow: { menu: {
    heading: `Connect ${quoted(nameOf(node, session))} to`,
    entries: targets.map((target): AddEntry => (flows[0] ? either(session, node, flows[0], target)
      : { kind: 'action', label: quoted(nameOf(target, session)), commands: [connect(session, node, target)] })),
  } } }]
}
