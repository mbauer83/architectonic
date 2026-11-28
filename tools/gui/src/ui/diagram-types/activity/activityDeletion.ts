/**
 * Deleting on the activity canvas (AC-25, AC-27, AC-28): a step in a plain chain goes at once and its neighbours are
 * joined, said in a notice with Undo (CC-B9); a branching step whose arms hold steps asks whether one arm stays inline
 * or every arm goes (Q7), worded with the arm labels; a lane holding steps asks where they move first, its neighbour
 * chosen to begin with (Q1). The joins and loose ends are the server's (`deletion.py`); this only asks the question it
 * waits for, in the shared choice prompt (CC-B11).
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { ChoicePrompt } from '../../../domain/canvasMenu'
import type { StructureLink, StructureNode } from '../../../domain/structureOffers'
import type { PartCommand, PartResolution } from '../../../ports/diagramWriteBodies'
import type { CanvasSession } from '../../lib/structureCanvases'
import { ARMS, LANE, lanesOf, named, nameOf, quoted, removePart, stepsIn } from './activityContent'

const remove = (node: string, resolution?: PartResolution): readonly PartCommand[] =>
  [{ op: 'diagram.part.remove', node, ...(resolution ? { resolution } : {}) }]

const plural = (count: number, noun: string): string => `${count} ${noun}${count === 1 ? '' : 's'}`

/** An arm's words: its own label (an else-if, a case), else the decision's label for that arm. */
export const armWords = (node: StructureNode, arm: StructureLink): string => {
  const own = arm.fields?.['label'] ?? (arm.connection === 'step-then' ? node.fields['then_label']
    : arm.connection === 'step-else' ? node.fields['else_label'] : null)
  // An arm with no words of its own is called by its connection: "then", "else", "fork-branch".
  return typeof own === 'string' && own.trim() ? own : arm.connection.replace('step-', '')
}

/** The arms that hold steps: those not going straight to where every arm meets. */
const heldArms = (session: CanvasSession, node: StructureNode): readonly StructureLink[] => {
  const arms = session.content.links.filter((link) => link.source === node.id && ARMS.includes(link.connection))
  const targets = arms.map((arm) => arm.target)
  const met = targets.find((target) => targets.filter((one) => one === target).length > 1)
  return arms.filter((arm) => arm.target !== met)
}

const armChoice = (session: CanvasSession, node: StructureNode, arms: readonly StructureLink[]): ChoicePrompt => ({
  title: `Delete ${quoted(nameOf(node, session))}?`,
  lead: `Its ${plural(arms.length, 'arm')} hold steps:`,
  items: arms.map((arm) => ({ name: armWords(node, arm),
    rest: ` — begins with ${quoted(named(session, arm.target))}` })),
  question: 'What happens to the steps in its arms?',
  options: [
    ...arms.map((arm) => ({ label: `Keep the ${quoted(armWords(node, arm))} branch inline`,
      detail: 'its steps stay in the flow where the decision was; the other arms go', commands:
        remove(node.id, { choice: 'keep-arm', to: arm.id }) })),
    { label: `Delete the steps of every arm too`, detail: null, commands: remove(node.id, { choice: 'remove-arms' }) },
  ],
  action: `Delete ${session.labelOf(node.kind).toLowerCase()}`,
})

const laneChoice = (session: CanvasSession, lane: StructureNode, held: readonly StructureNode[]): ChoicePrompt => {
  const lanes = lanesOf(session.content)
  const index = lanes.indexOf(lane)
  const others = [lanes[index - 1], lanes[index + 1], ...lanes].filter((one, at, all): one is StructureNode =>
    one !== undefined && one.id !== lane.id && all.indexOf(one) === at)
  return {
    title: `Delete ${quoted(nameOf(lane))}?`,
    lead: `It holds ${plural(held.length, 'step')}:`,
    items: held.map((step) => ({ name: nameOf(step, session),
      rest: ` · ${session.labelOf(step.kind).toLowerCase()}` })),
    question: lanes.length <= 2 ? `Only one ${session.labelOf(LANE).toLowerCase()} will remain (A2): an activity `
      + `usually has at least two. Where do its steps move?` : 'Where do its steps move?',
    options: [{ label: 'Move them to…', detail: 'each keeps its place in the flow', values: others.map((one) => ({
      label: nameOf(one), commands: remove(lane.id, { choice: 'move-held', to: one.id }) })) }],
    action: `Move ${plural(held.length, 'step')} and delete`,
  }
}

/** The entry that deletes `node`: at once with a notice, or after the question its deletion waits for. */
export const deletionEntry = (session: CanvasSession, node: StructureNode): AddEntry => {
  const name = quoted(nameOf(node, session))
  const label = `Delete ${name}`
  const held = node.kind === LANE ? stepsIn(session.content, node.id) : []
  const arms = node.kind === LANE ? [] : heldArms(session, node)
  if (held.length) return { kind: node.kind, label: `${label}…`, key: 'Del', danger: true, commands: [],
    follow: { choice: laneChoice(session, node, held) } }
  if (arms.length > 1) return { kind: node.kind, label: `${label}…`, key: 'Del', danger: true, commands: [],
    follow: { choice: armChoice(session, node, arms) } }
  return { kind: node.kind, label, key: 'Del', danger: true, commands: [removePart(node.id)],
    tells: `${session.labelOf(node.kind)} ${name} deleted.` }
}
