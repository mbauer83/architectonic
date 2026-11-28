/**
 * The activity canvas's drags (AC-5, AC-20): a lane's header dragged along the lanes reorders it — its steps move
 * with it, the flow is unchanged; a step dragged sideways into another lane moves there, at the same place in the
 * flow. Anywhere else the drag means nothing (no text, OD-refused-drop's "short text" is for places that refuse).
 */
import type { PictureReading } from '../../../domain/canvasPicture'
import type { CanvasGesture, CanvasSession, CanvasWhere, GestureAt, PicturePoint } from '../../lib/structureCanvases'
import { LANE, isStep, laneOf, lanesOf, moveToLane, nameOf, nodeOf } from './activityContent'
import { laneHeaderHeight } from './activityLaneMenus'

const bandAt = (reading: PictureReading, at: PicturePoint) => reading.places.find((place) => place.kind === LANE
  && place.box.height > laneHeaderHeight && at.x >= place.box.x && at.x <= place.box.x + place.box.width) ?? null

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
  over: (_where, at): GestureAt | null => {
    const band = bandAt(reading, at)
    if (!band || band.node === laneOf(session.content, step)) return null
    const lane = nodeOf(session.content, band.node)
    return lane ? { says: `into ${nameOf(lane)} — same place in the flow`, marks: [{ box: band.box, tone: 'target' }],
      release: { commands: [moveToLane(session, step, lane.id)] } } : null
  },
})

export const activityPressAt = (
  where: CanvasWhere, _at: PicturePoint, reading: PictureReading, session: CanvasSession,
): CanvasGesture | null => {
  const node = nodeOf(session.content, where.place?.node ?? null)
  if (!node || !where.place) return null
  if (node.kind === LANE) return where.place.box.height <= laneHeaderHeight ? laneDrag(session, node.id, reading) : null
  return isStep(node) ? stepDrag(session, node.id, reading) : null
}
