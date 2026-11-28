/**
 * What an activity "+" stands for, carried in its insertion point's id: the flow it splices (or the step it follows
 * where a chain ends), the lane it sits in — where its step is inserted (owner OD-r2) — the groupings the new step
 * joins, and, for a "+" past a partition's box, that partition. The picture reader writes it; the menus read it back.
 */
import type { InsertionPoint } from '../../../domain/canvasPicture'
import type { StructureContent } from '../../../domain/structureOffers'
import type { InsertPlace } from './activityContent'

export interface FlowPoint {
  readonly link: string | null
  readonly after: string | null
  readonly lane: string
  readonly joins: readonly string[]
  /** The partition this "+" is past: what is inserted there is outside it. */
  readonly beyond?: string
}

const PREFIX = 'flow:'

export const pointId = (point: FlowPoint): string => `${PREFIX}${JSON.stringify(point)}`

/** The flow point an insertion point's id carries, or null where it is none of the activity's. */
export const flowPoint = (point: InsertionPoint | null): FlowPoint | null => {
  if (!point?.id.startsWith(PREFIX)) return null
  const read: unknown = JSON.parse(point.id.slice(PREFIX.length))
  return typeof read === 'object' && read !== null && 'lane' in read ? read as FlowPoint : null
}

/** Where a step inserted at the point goes, read against the content as it now stands; null where it is gone. */
export const insertPlace = (content: StructureContent, point: FlowPoint): InsertPlace | null => {
  const link = point.link === null ? null : content.links.find((one) => one.id === point.link) ?? null
  if (point.link !== null && link === null) return null
  return { lane: point.lane, link, after: point.after, groupings: point.joins }
}
