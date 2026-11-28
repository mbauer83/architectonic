/**
 * What the activity picture alone does not say (AC-16, Q22): an object node placed on empty lane space is drawn with
 * no flow in or out, which reads like any other box; an amber "not in the flow" tag beside it says so until a flow
 * joins it.
 */
import type { PictureReading } from '../../../domain/canvasPicture'
import type { CanvasNotice, CanvasSession } from '../../lib/structureCanvases'
import { flowsFrom, flowsInto } from './activityContent'

/** How far right of its box the tag stands. */
const BESIDE = 4

export const activityNotices = (reading: PictureReading, session: CanvasSession): readonly CanvasNotice[] =>
  session.content.nodes.filter((node) => node.kind === 'object_node'
    && flowsFrom(session.content, node.id).length === 0 && flowsInto(session.content, node.id).length === 0)
    .flatMap((node): CanvasNotice[] => {
      const box = reading.places.find((place) => place.node === node.id)?.box
      return box ? [{ x: box.x + box.width + BESIDE, y: box.y, text: 'not in the flow — connect it', tone: 'warn' }]
        : []
    })
