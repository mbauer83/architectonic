/**
 * What a canvas reads from a diagram's picture to offer adding at the pointer (owner 2026-11-27, OD-pointer):
 * the places the picture draws — each a node of the diagram's own content, with the box it is drawn in — and the
 * insertion points between them, each naming where a new part would go.
 *
 * Each diagram type reads its own picture (`ui/lib/pictureReaders.ts`); the canvas core asks only these questions
 * of the reading and names no type. Coordinates are the picture's own (SVG user units).
 */
import type { Extent } from './layout/geometry'

/** A box in picture coordinates. */
export interface PictureBox {
  readonly x: number
  readonly y: number
  readonly width: number
  readonly height: number
}

/** One node of the diagram's content as the picture draws it. A node may be drawn in more than one box. */
export interface PicturePlace {
  readonly node: string
  readonly kind: string
  readonly box: PictureBox
  /** The smallest it may be sized to, where the type sizes it at all: the room its text needs. */
  readonly least?: { readonly width: number; readonly height: number }
}

/** Where a new part goes along its kind's order: after a node, or at an index. */
export type InsertionAt = { readonly after: string } | { readonly index: number }

/**
 * A point a part may be inserted at: where it is drawn, the node it would belong to (null: the paper), where it
 * goes in its kind's order, and the heading the menu opened there names the place by.
 */
export interface InsertionPoint {
  readonly id: string
  readonly x: number
  readonly y: number
  readonly container: string | null
  readonly at: InsertionAt | null
  readonly heading: string
}

/**
 * A picture as read: its places and its insertion points; and the parts drawn inside a node (a card's rows, DT-16,
 * DT-27), which a pointer does not hit as places — a click on a row still means its card — but which may be chosen
 * one by one (`Shift`+click, the keyboard) and are outlined when they are.
 */
export interface PictureReading {
  readonly places: readonly PicturePlace[]
  readonly points: readonly InsertionPoint[]
  readonly parts?: readonly PicturePlace[]
}

/** The part drawn under a point, or null. */
export const partAt = (reading: PictureReading, x: number, y: number): PicturePlace | null =>
  reading.parts?.find((part) => boxContains(part.box, x, y)) ?? null

export const EMPTY_READING: PictureReading = { places: [], points: [] }

/** The extent a box spans: the layout rules reason in extents, the picture's readers in boxes. */
export const extentOfBox = (box: PictureBox): Extent =>
  ({ left: box.x, top: box.y, right: box.x + box.width, bottom: box.y + box.height })

/** The box an extent spans. */
export const boxOfExtent = (extent: Extent): PictureBox =>
  ({ x: extent.left, y: extent.top, width: extent.right - extent.left, height: extent.bottom - extent.top })

/** Whether a box holds a point. */
export const boxContains = (box: PictureBox, x: number, y: number): boolean =>
  x >= box.x && x <= box.x + box.width && y >= box.y && y <= box.y + box.height

/** The innermost place at a point — the smallest box that contains it — or null where only the paper is. */
export const pointAt = (reading: PictureReading, x: number, y: number): PicturePlace | null =>
  reading.places.filter((place) => boxContains(place.box, x, y))
    .reduce<PicturePlace | null>((best, place) =>
      best === null || place.box.width * place.box.height < best.box.width * best.box.height ? place : best, null)

/** The insertion point nearest a point within `reach`, or null: only that one shows on hover (Q33-A). */
export const nearestPoint = (
  points: readonly InsertionPoint[], x: number, y: number, reach: number,
): InsertionPoint | null =>
  points.map((point) => ({ point, distance: Math.hypot(point.x - x, point.y - y) }))
    .filter((one) => one.distance <= reach)
    .reduce<{ point: InsertionPoint; distance: number } | null>((best, one) =>
      best === null || one.distance < best.distance ? one : best, null)?.point ?? null

/**
 * The place and the insertion point under a point of the picture. Over a place whose box holds insertion points of
 * its own node, the point is the nearest of those within `ownReach` — a lifeline's stem holds only its slots, so any
 * reach is its own (`Infinity`), while a band holding flows has room of its own away from them, where the band itself
 * is meant (a finite reach); over the paper, the nearest point within `paperReach`.
 */
export const whereIn = (
  reading: PictureReading, x: number, y: number, reach: { readonly own: number; readonly paper: number },
): { readonly place: PicturePlace | null; readonly point: InsertionPoint | null } => {
  const place = pointAt(reading, x, y)
  if (!place) return { place, point: nearestPoint(reading.points, x, y, reach.paper) }
  const own = reading.points.filter((point) => point.container === place.node && boxContains(place.box, point.x,
    point.y))
  return { place, point: nearestPoint(own, x, y, reach.own) }
}

/** How many numbers each absolute path command takes per segment, and which two of them are the point it reaches. */
const SEGMENTS: Readonly<Record<string, { readonly size: number; readonly point: readonly number[] }>> = {
  M: { size: 2, point: [0, 1] }, L: { size: 2, point: [0, 1] }, T: { size: 2, point: [0, 1] },
  Q: { size: 4, point: [2, 3] }, S: { size: 4, point: [2, 3] }, C: { size: 6, point: [4, 5] },
  A: { size: 7, point: [5, 6] },
}

/**
 * The points an SVG path passes through (each segment's end), read from its `d` as PlantUML writes it: absolute
 * commands. An arc's radii, rotation and flags are not points, nor are a curve's control points; `H`, `V`, `Z` and
 * relative commands add none.
 */
export const pathPoints = (d: string): readonly (readonly [number, number])[] =>
  [...d.matchAll(/([A-Za-z])([^A-Za-z]*)/g)].flatMap(([, command, rest]) => {
    const segment = SEGMENTS[command]
    const numbers = (rest.match(/-?\d+(?:\.\d+)?(?:e-?\d+)?/gi) ?? []).map(Number)
    return segment ? Array.from({ length: Math.floor(numbers.length / segment.size) }, (_, at) =>
      [numbers[at * segment.size + segment.point[0]], numbers[at * segment.size + segment.point[1]]] as const) : []
  })
