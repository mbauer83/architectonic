/**
 * "Connect to…" (`C`) on a step (AC-24, AC-18, AC-26): the steps it may flow to, listed by name. A step with no way
 * on is connected at once — how a loose end a deletion left is reconnected. A step that already flows on has one way
 * on (A6), so choosing a target asks which is meant: replace its flow with one to the target, or add a decision here
 * whose arms go to both, named in place in its strip. On a branching step it points one of its arms elsewhere (AC-17);
 * an end has no way on. Every target list is judged by the server before a target is chosen (CC-B7: the module rules
 * are not mirrored here), so a target making a loop the drawing cannot express (W049) is dimmed, saying so.
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { StructureLink, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { CanvasSession } from '../../lib/structureCanvases'
import { ARMS, flowsFrom, insertStep, isStep, laneOf, nameOf, quoted, stepsOf } from './activityContent'
import { armWords } from './activityDeletion'

const BRANCHING = new Set(['decision', 'switch', 'fork', 'end'])
/** What a target list is judged by: a loop the drawing cannot express (W049, Q20). */
export const LOOPS: readonly string[] = ['W049']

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
    heading: `${quoted(nameOf(source, session))} already flows on`, judgedBy: LOOPS,
    entries: [
      { kind: 'action', label: `Replace: flow to ${name} instead`, commands: [
        { op: 'diagram.part.disconnect', link: flow.id }, connect(session, source, target)] },
      ...(elsewhere && session.structure.kinds.includes('decision') ? [{ kind: 'decision', label: 'Add a decision here',
        commands: [...decided.filter((one) => one !== decision), elsewhere], names: elsewhere.node }] : []),
    ],
  } } }
}

/** An arm of a branching step pointed at `target` instead: the same kind of arm, keeping its own words. */
export const repointed = (session: CanvasSession, node: StructureNode, arm: StructureLink, target: StructureNode):
  AddEntry => ({ kind: target.kind, label: quoted(nameOf(target, session)), commands: [
  { op: 'diagram.part.disconnect', link: arm.id },
  { op: 'diagram.part.connect', link: session.mint(`${node.id}-${arm.connection}`), connection: arm.connection,
    source: node.id, target: target.id, ...(arm.fields && Object.keys(arm.fields).length ? { fields: arm.fields }
      : {}) },
] })

/**
 * "Connect to…" on a branching step (AC-17): one of its arms pointed elsewhere — the arm chosen first, then its
 * target from a list the server judges, so a target whose loop the drawing cannot express (W049) is dimmed with why.
 */
const repointEntry = (session: CanvasSession, node: StructureNode): AddEntry[] => {
  const arms = flowsFrom(session.content, node.id).filter((link) => ARMS.includes(link.connection))
  return arms.length ? [{ kind: node.kind, label: 'Point an arm elsewhere', key: 'C', commands: [], follow: { menu: {
    heading: `Point an arm of ${quoted(nameOf(node, session))} elsewhere`,
    entries: arms.map((arm): AddEntry => {
      const words = `the ${quoted(armWords(node, arm))} arm`
      return { kind: node.kind, label: words, commands: [], follow: { menu: {
        heading: `Point ${words} to`, judgedBy: LOOPS,
        entries: stepsOf(session.content).filter((one) => one.id !== node.id && one.id !== arm.target)
          .map((target) => repointed(session, node, arm, target)),
      } } }
    }),
  } } }] : []
}

export const connectEntry = (session: CanvasSession, node: StructureNode): AddEntry[] => {
  if (node.kind !== 'end' && BRANCHING.has(node.kind)) return repointEntry(session, node)
  if (BRANCHING.has(node.kind) || !isStep(node)) return []
  const flows = flowsFrom(session.content, node.id).filter((link) => !ARMS.includes(link.connection))
  const targets = stepsOf(session.content).filter((one) => one.id !== node.id
    && !flows.some((link) => link.target === one.id))
  if (!targets.length) return []
  return [{ kind: 'action', label: 'Connect to', key: 'C', commands: [], follow: { menu: {
    heading: `Connect ${quoted(nameOf(node, session))} to`, judgedBy: LOOPS,
    entries: targets.map((target): AddEntry => (flows[0] ? either(session, node, flows[0], target)
      : { kind: 'action', label: quoted(nameOf(target, session)), commands: [connect(session, node, target)] })),
  } } }]
}
