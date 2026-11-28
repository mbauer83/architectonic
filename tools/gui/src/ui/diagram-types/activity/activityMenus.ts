/**
 * What an activity canvas offers at a place (sketch 03, AC-1 … AC-8, AC-24): on the paper of a diagram with no lane,
 * above the lanes, in a lane, on a lane's header, on a "+" of a flow, on a step. Only what may be done there is
 * listed (OD-norefuse); two lanes — the least an activity holds — come as one step (CC-B4, AC-2).
 */
import type { CanvasMenu, CanvasSession, CanvasWhere } from '../../lib/structureCanvases'
import { LANE, createLane, isStep, lanesOf, named, nodeOf, placeStep } from './activityContent'
import { flowPoint } from './activityPoints'
import { flowMenu } from './activityFlowMenu'
import { deletionEntry } from './activityDeletion'
import { laneHeaderHeight, laneMenu } from './activityLaneMenus'
import { stepMenu } from './activityStepMenus'

/** No lane yet (written outside the canvas, AC-1): two lanes here, or two lanes with an action in the first. */
const noLanes = (session: CanvasSession): CanvasMenu => {
  const first = createLane(session, 0)
  const second = createLane(session, 1, 1)
  const noun = session.labelOf(LANE).toLowerCase()
  const action = first.op === 'diagram.part.create' ? placeStep(session, 'action', first.node) : []
  const made = action[0]
  return {
    heading: 'Here',
    entries: [
      { kind: LANE, label: `Two ${noun}s here`, commands: [first, second],
        ...(first.op === 'diagram.part.create' ? { names: first.node } : {}) },
      { kind: 'action', label: `Two ${noun}s, with an action in the first`, commands: [first, second, ...action],
        ...(made?.op === 'diagram.part.create' ? { names: made.node } : {}) },
    ],
  }
}

/** Above the lanes (AC-4): only another lane; nothing step-like. */
const aboveLanes = (session: CanvasSession): CanvasMenu => {
  const lane = createLane(session, lanesOf(session.content).length)
  return { heading: `Above the ${session.labelOf(LANE).toLowerCase()}s`, entries: [
    { kind: LANE, label: `${session.labelOf(LANE)} at the right end`, commands: [lane],
      ...(lane.op === 'diagram.part.create' ? { names: lane.node } : {}) },
  ] }
}

/** The menu at a place of an activity picture. */
export const activityMenuAt = (where: CanvasWhere, session: CanvasSession): CanvasMenu => {
  const { point, place } = where
  if (point && flowPoint(point)) return flowMenu(session, point)
  const node = nodeOf(session.content, place?.node ?? null)
  if (node?.kind === LANE && place) return laneMenu(session, node, place.box.height <= laneHeaderHeight)
  if (node && isStep(node)) return stepMenu(session, node)
  if (node) return { heading: named(session, node.id), entries: [deletionEntry(session, node)] }
  if (lanesOf(session.content).length === 0) return noLanes(session)
  return aboveLanes(session)
}
