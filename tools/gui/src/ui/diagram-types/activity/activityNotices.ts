/**
 * What the activity picture alone does not say, pinned beside it: an object node placed on empty lane space is drawn
 * with no flow in or out, which reads like any other box, so an amber "not in the flow" tag says so until a flow joins
 * it (AC-16, Q22); and a switch or a fork grows another arm from a button beside it — "+ case", "+ branch" — as its
 * menu offers (AC-13, AC-14).
 */
import type { PictureReading } from '../../../domain/canvasPicture'
import type { CanvasNotice, CanvasSession } from '../../lib/structureCanvases'
import { flowsFrom, flowsInto } from './activityContent'
import { growEntry } from './activityStepMenus'

/** How far right of its box a tag stands. */
const BESIDE = 4

const boxOf = (reading: PictureReading, node: string) => reading.places.find((place) => place.node === node)?.box

const unconnected = (reading: PictureReading, session: CanvasSession): readonly CanvasNotice[] =>
  session.content.nodes.filter((node) => node.kind === 'object_node'
    && flowsFrom(session.content, node.id).length === 0 && flowsInto(session.content, node.id).length === 0)
    .flatMap((node): CanvasNotice[] => {
      const box = boxOf(reading, node.id)
      return box ? [{ x: box.x + box.width + BESIDE, y: box.y, text: 'not in the flow — connect it', tone: 'warn' }]
        : []
    })

/** "+ case" beside a switch, "+ branch" beside a fork: the menu's entry, where the new arm grows. */
const growing = (reading: PictureReading, session: CanvasSession): readonly CanvasNotice[] =>
  session.content.nodes.filter((node) => node.kind === 'switch' || node.kind === 'fork').flatMap((node) => {
    const box = boxOf(reading, node.id)
    const [entry] = growEntry(session, node)
    return box && entry ? [{ x: box.x + box.width + BESIDE, y: box.y, text: entry.label, tone: 'act' as const,
      entry }] : []
  })

export const activityNotices = (reading: PictureReading, session: CanvasSession): readonly CanvasNotice[] =>
  [...unconnected(reading, session), ...growing(reading, session)]
