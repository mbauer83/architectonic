/**
 * What a canvas reads from a diagram's picture to offer adding at the pointer (owner 2026-11-27, OD-pointer):
 * the places the picture draws — each a node of the diagram's own content, with the box it is drawn in — and the
 * insertion points between them, each naming where a new part would go.
 *
 * Each diagram type reads its own picture (`ui/lib/pictureReaders.ts`); the canvas core asks only these questions
 * of the reading and names no type. Coordinates are the picture's own (SVG user units).
 */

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
