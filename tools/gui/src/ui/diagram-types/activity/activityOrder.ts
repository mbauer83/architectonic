/**
 * The activity canvas's keyboard and selection (AC-22, AC-23, AC-29, CC-K5): `Tab` visits the lane headers left to
 * right, then the steps in flow order — an arm's steps before the next arm's — then notes and groupings; ↑↓ walk the
 * flow, ←→ go between lanes and into arms; `Alt`+←→ reorder a lane or move a step to the next lane, `Alt`+↑↓ along the
 * flow; several consecutive steps may be grouped in a partition or made an interruptible region (finding 8: only
 * consecutive).
 */
import type { AddEntry } from '../../../domain/partCommands'
import type { PictureReading } from '../../../domain/canvasPicture'
import type { StructureNode } from '../../../domain/structureOffers'
import type { PartCommand, PartEnd } from '../../../ports/diagramWriteBodies'
import type { CanvasArrow, CanvasMenu, CanvasSession, CanvasStep } from '../../lib/structureCanvases'
import {
  LANE, MEMBERSHIP, PARTITION, REGION, flowsFrom, flowsInto, isStep, laneOf, lanesOf, nameOf, nodeOf, quoted,
  removePart, stepsOf, moveToLane,
} from './activityContent'
import { flowMenu } from './activityFlowMenu'
import { afterPoint } from './activityStepMenus'
import { shiftAlongFlow } from './activityShift'

/** The steps in flow order: from each step nothing flows into, depth first, arms in their order. */
const flowOrder = (session: CanvasSession): readonly string[] => {
  const seen: string[] = []
  const visit = (id: string): void => {
    if (seen.includes(id) || !nodeOf(session.content, id) || !isStep(nodeOf(session.content, id)!)) return
    seen.push(id)
    flowsFrom(session.content, id).forEach((link) => visit(link.target))
  }
  const steps = stepsOf(session.content)
  steps.filter((step) => flowsInto(session.content, step.id).length === 0).forEach((step) => visit(step.id))
  steps.forEach((step) => visit(step.id))
  return seen
}

/** The "+"s drawn after a step (one in each lane a crossing flow passes), in the order the picture holds them. */
const plusesAfter = (reading: PictureReading | null, step: string): readonly string[] =>
  reading?.points.filter((point) => point.at !== null && 'after' in point.at && point.at.after === step)
    .map((point) => point.id) ?? []

/** Lanes left to right, then each step followed by its "+"s (AC-10), then notes and groupings. */
export const readingOrder = (session: CanvasSession, reading: PictureReading | null): readonly string[] => [
  ...lanesOf(session.content).map((lane) => lane.id),
  ...flowOrder(session).flatMap((step) => [step, ...plusesAfter(reading, step)]),
  ...session.content.nodes.filter((node) => !isStep(node) && node.kind !== LANE).map((node) => node.id),
]

export const neighbourOf = (node: string, arrow: CanvasArrow, session: CanvasSession): string | null => {
  const found = nodeOf(session.content, node)
  if (found?.kind === LANE) {
    const lanes = lanesOf(session.content)
    const at = lanes.indexOf(found) + (arrow === 'ArrowRight' ? 1 : arrow === 'ArrowLeft' ? -1 : 0)
    return arrow === 'ArrowDown' ? stepsOf(session.content).find((step) => laneOf(session.content, step.id) === node)
      ?.id ?? null : lanes[at]?.id ?? null
  }
  const order = flowOrder(session)
  const at = order.indexOf(node)
  switch (arrow) {
    case 'ArrowDown': return order[at + 1] ?? null
    case 'ArrowUp': return order[at - 1] ?? null
    case 'ArrowRight': return flowsFrom(session.content, node)[1]?.target ?? null
    case 'ArrowLeft': return flowsInto(session.content, node)[0]?.source ?? null
  }
}

/** `Alt`+←→: a lane one place along, or a step into the next lane — same place in the flow; `Alt`+↑↓: a step one place
 * along its flow (AC-29). */
export const stepOf = (node: string, arrow: CanvasArrow, session: CanvasSession): CanvasStep | null => {
  const found = nodeOf(session.content, node)
  if (!found) return null
  if (arrow === 'ArrowUp' || arrow === 'ArrowDown') {
    return isStep(found) ? shiftAlongFlow(session, node, arrow === 'ArrowDown') : null
  }
  const lanes = lanesOf(session.content)
  const by = arrow === 'ArrowRight' ? 1 : -1
  if (found.kind === LANE) {
    const to = lanes.indexOf(found) + by
    return to < 0 || to >= lanes.length ? { refused: `${quoted(nameOf(found))} is already at that end` }
      : { commands: [{ op: 'diagram.part.move', node, at: { index: to } }],
        says: `${nameOf(found)} → column ${to + 1} (was ${to + 1 - by}); its steps move with it, `
          + 'the flow is unchanged' }
  }
  const here = lanes.findIndex((lane) => lane.id === laneOf(session.content, node))
  const to = lanes[here + by]
  return to ? { commands: [moveToLane(session, node, to.id)], says: `into ${nameOf(to)} — same place in the flow` }
    : null
}

/** Whether the steps follow one another: one way in from outside them, one way on, each the next's only way in. */
export const consecutive = (session: CanvasSession, nodes: readonly string[]): boolean => {
  const inside = new Set(nodes)
  const entered = nodes.filter((id) => flowsInto(session.content, id).some((link) => !inside.has(link.source)))
  const internal = nodes.flatMap((id) => flowsFrom(session.content, id).filter((link) => inside.has(link.target)))
  return nodes.length > 0 && entered.length <= 1 && internal.length === nodes.length - 1
}

const grouping = (session: CanvasSession, kind: string, nodes: readonly string[], more: readonly PartEnd[] = []):
  PartCommand => {
  const node = session.mint(kind)
  return { op: 'diagram.part.create', node, kind, fields: { label: '' }, ends: [
    ...nodes.map((step, index) => ({ connection: MEMBERSHIP[kind], node: step, link: `${node}-m${index}` })), ...more] }
}

/** "Make interruptible region…" (AC-23): where the flow goes when interrupted — a step outside it — then one step. */
const regionEntry = (session: CanvasSession, nodes: readonly string[]): AddEntry => ({
  kind: REGION, label: `Make ${session.labelOf(REGION).toLowerCase()}…`, commands: [], follow: { menu: {
    heading: 'Where does the flow go when this is interrupted?',
    entries: stepsOf(session.content).filter((step) => !nodes.includes(step.id)).map((step) => {
      const made = grouping(session, REGION, nodes, [{ connection: 'region-interrupt', node: step.id,
        link: session.mint('interrupt') }])
      return { kind: step.kind, label: nameOf(step, session), commands: [made] }
    }),
  } },
})

export const activitySelectionMenu = (nodes: readonly string[], session: CanvasSession): CanvasMenu | null => {
  const steps = nodes.map((id) => nodeOf(session.content, id)).filter((one): one is StructureNode =>
    one !== null && isStep(one))
  if (steps.length < 2) return null
  const ids = steps.map((step) => step.id)
  const together = consecutive(session, ids)
  const partition = grouping(session, PARTITION, ids)
  return { heading: `${steps.length} steps`, entries: [
    ...(together ? [{ kind: PARTITION, label: `Group in ${session.labelOf(PARTITION).toLowerCase()}…`, key: 'G',
      commands: [partition], ...(partition.op === 'diagram.part.create' ? { names: partition.node } : {}) },
    regionEntry(session, ids)] : []),
    { kind: 'action', label: `Delete ${steps.length} steps`, danger: true, commands: ids.map(removePart),
      tells: `${steps.length} steps deleted.` },
  ] }
}

/** `N` at a step: the menu of the "+" right after it (CC-K1). */
export const activityNewAt = (node: string, session: CanvasSession): CanvasMenu => {
  const found = nodeOf(session.content, node)
  const point = found ? afterPoint(session, found) : null
  return point ? flowMenu(session, point) : { heading: found ? nameOf(found, session) : '', entries: [] }
}

export const activityKeyRefusal = (key: string, nodes: readonly string[], session: CanvasSession): string | null =>
  key.toLowerCase() === 'g' && nodes.length > 1 && !consecutive(session, nodes)
    ? 'only steps that follow one another can be grouped in a partition' : null
