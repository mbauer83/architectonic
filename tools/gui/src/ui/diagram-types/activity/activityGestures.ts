/**
 * The activity canvas's drags (AC-5, AC-20, AC-21, AC-26): a lane's header dragged along the lanes reorders it — its
 * steps move with it, the flow is unchanged; a step dragged onto another "+" moves there in the flow, where it left
 * joined; dragged sideways into another lane it moves there, at the same place in the flow; a loose end's stub dragged
 * onto a step reconnects it; an arm's end dragged onto another step points the arm there (AC-17,
 * `activityArmDrag`). Anywhere else the drag means nothing (no text: OD-refused-drop's short text is for places
 * that refuse).
 */
import type { PictureBox, PictureReading } from '../../../domain/canvasPicture'
import type {
  CanvasGesture, CanvasSession, CanvasStep, CanvasWhere, GestureAt, GestureMark, PicturePoint,
} from '../../lib/structureCanvases'
import { LANE, isStep, laneOf, lanesOf, moveToLane, nameOf, nodeOf } from './activityContent'
import { laneHeaderHeight } from './activityLaneMenus'
import { flowPoint } from './activityPoints'
import { moveInFlow, reconnect } from './activityFlowMoves'
import { armDragAt } from './activityArmDrag'

/** Half the side of the outline drawn round the "+" a step would be dropped on. */
const PLUS = 9

const bandAt = (reading: PictureReading, at: PicturePoint) => reading.places.find((place) => place.kind === LANE
  && place.box.height > laneHeaderHeight && at.x >= place.box.x && at.x <= place.box.x + place.box.width) ?? null

/** What a proposed step means at the pointer: its tag and what its release applies, or why it cannot go there. */
const meant = (step: CanvasStep | null, marks: readonly GestureMark[]): GestureAt | null =>
  step === null ? null : 'refused' in step ? { refused: step.refused, marks }
    : { says: step.says, marks, release: { commands: step.commands } }

const laneDrag = (session: CanvasSession, lane: string, reading: PictureReading): CanvasGesture => ({
  over: (_where, at): GestureAt | null => {
    const band = bandAt(reading, at)
    const lanes = lanesOf(session.content)
    const from = lanes.findIndex((one) => one.id === lane)
    const to = band ? lanes.findIndex((one) => one.id === band.node) : -1
    if (!band || to < 0 || to === from) return null
    const name = nameOf(lanes[from])
    const held = session.content.nodes.filter((node) => laneOf(session.content, node.id) === lane).length
    return { says: `${name} → column ${to + 1} (was ${from + 1}); its ${held} steps move with it, `
      + 'the flow is unchanged',
      marks: [{ box: band.box, tone: 'target' }],
      release: { commands: [{ op: 'diagram.part.move', node: lane, at: { index: to } }] } }
  },
})

const stepDrag = (session: CanvasSession, step: string, reading: PictureReading): CanvasGesture => ({
  over: (where, at): GestureAt | null => {
    const point = flowPoint(where.point)
    if (point && where.point) {
      const around: PictureBox = { x: where.point.x - PLUS, y: where.point.y - PLUS, width: 2 * PLUS,
        height: 2 * PLUS }
      return meant(moveInFlow(session, step, point, where.point.heading), [{ box: around, tone: 'target' }])
    }
    const band = bandAt(reading, at)
    if (!band || band.node === laneOf(session.content, step)) return null
    const lane = nodeOf(session.content, band.node)
    return lane ? { says: `into ${nameOf(lane)} — same place in the flow`, marks: [{ box: band.box, tone: 'target' }],
      release: { commands: [moveToLane(session, step, lane.id)] } } : null
  },
})

/** From a loose end's stub: over a step, the flow it would gain, the step outlined. */
const stubDrag = (session: CanvasSession, loose: string): CanvasGesture => ({
  over: (where): GestureAt | null => {
    const onto = nodeOf(session.content, where.place?.node ?? null)
    return onto && where.place ? meant(reconnect(session, loose, onto), [{ box: where.place.box, tone: 'target' }])
      : null
  },
})

export const activityPressAt = (
  where: CanvasWhere, at: PicturePoint, reading: PictureReading, session: CanvasSession,
): CanvasGesture | null => {
  if (where.looseEnd) return stubDrag(session, where.looseEnd)
  const arm = armDragAt(session, reading, at)
  if (arm) return arm
  const node = nodeOf(session.content, where.place?.node ?? null)
  if (!node || !where.place) return null
  if (node.kind === LANE) return where.place.box.height <= laneHeaderHeight ? laneDrag(session, node.id, reading) : null
  return isStep(node) ? stepDrag(session, node.id, reading) : null
}
