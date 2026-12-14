/**
 * How the canvas draws its picture: where a shape is taken to drag it, where its handles sit, how a
 * breach is marked, and a course as SVG points. The order it is painted in is `canvasPaintOrder`; what each piece
 * is drawn *with* is PlantUML's own drawing (`canvasShapeDrawing`, `canvasLineDrawing`).
 */
import type { Extent, Point } from '../../../domain/layout/geometry'
import { centreOf } from '../../../domain/layout/geometry'
import type { Handle } from '../../../domain/layout/canvasArrangement'
import { HANDLES } from '../../../domain/layout/canvasArrangement'
import type { Breach } from '../../../domain/layout/canvasBreaches'
import { distinctBreaches } from '../../../domain/layout/canvasBreaches'

/**
 * Where a shape is taken to drag it. An element: its whole outline. A box with a title: its title band,
 * *bandDepth* deep, across the box's full width (owner rule) — its body selects rather than drags, so a
 * box can be pressed without moving everything in it. Not the band a line keeps out of, which is only
 * as wide as the title (`routingBandOf`): the two are different regions and are kept apart.
 */
export const dragRegionOf = (now: Extent, bandDepth?: number): Extent =>
  bandDepth === undefined ? now : { ...now, bottom: Math.min(now.bottom, now.top + bandDepth) }

/** A handle's side on screen, in pixels: the same however far the picture is zoomed (ArchiMate's canvas and the
 * structure canvases alike). */
export const HANDLE_PIXELS = 9

/** Each resize handle of *extent*, at its corner or the middle of its side. */
export const handlesOf = (extent: Extent): { handle: Handle; at: Point }[] => {
  const middle = centreOf(extent)
  const x: Record<string, number> = { w: extent.left, e: extent.right }
  const y: Record<string, number> = { n: extent.top, s: extent.bottom }
  return HANDLES.map((handle) => ({
    handle,
    at: {
      x: [...handle].map((side) => x[side]).find((value) => value !== undefined) ?? middle.x,
      y: [...handle].map((side) => y[side]).find((value) => value !== undefined) ?? middle.y,
    },
  }))
}

/**
 * The handles of a box, which is moved by the band along its top edge (`dragRegionOf`): the one in the
 * middle of that edge stands above it, *handleSide* across, so the band stays the box's to be pressed.
 * On the edge it covered the middle of the band, and a press there resized a selected box.
 */
export const handlesOfBox = (extent: Extent, handleSide: number): { handle: Handle; at: Point }[] =>
  handlesOf(extent).map((one) => (
    one.handle === 'n' ? { ...one, at: { ...one.at, y: one.at.y - handleSide / 2 } } : one
  ))

export const pointsAttribute = (course: readonly Point[]): string =>
  course.map((point) => `${point.x},${point.y}`).join(' ')

/**
 * A breach as the canvas marks it while the layout is checked: never a restyling of a line, and never
 * a word on the picture. The stretch that breaks the rule is traced in a thin dashed band — or, for a
 * breach of the whole relation, each end is outlined; for two boxes over each other, the area both cover
 * — and what it breaks is said on hover.
 */
export interface BreachMark {
  readonly key: string
  readonly breach: Breach
  readonly frames: readonly Extent[]
}

/** One mark per breach a reader is shown; *endsOf* is where a relation's two ends are now. */
export const breachMarksOf = (
  breaches: readonly Breach[], endsOf: (relation: number) => readonly Extent[],
): BreachMark[] =>
  distinctBreaches(breaches).map(({ key, breach }) =>
    ({ key, breach, frames: breach.area ? [breach.area] : breach.at.length >= 2 ? [] : endsOf(breach.relation) }))


/** The least a breach mark is drawn on screen, either way, in pixels: a pointer's target, at any zoom. */
export const LEAST_MARK_PIXELS = 24

/** How far an outline stands off what it outlines, in pixels. */
const OUTLINE_GAP = 3

/**
 * Where an outline round *extent* is drawn, *pixel* being one screen pixel in picture units: a few pixels off it,
 * grown about its middle to `LEAST_MARK_PIXELS` either way where the zoom draws it smaller (owner walk 3, 10a).
 */
export const outlineOf = (extent: Extent, pixel: number): Extent => {
  const gap = OUTLINE_GAP * pixel
  const least = LEAST_MARK_PIXELS * pixel
  const middle = centreOf(extent)
  const half = (side: number): number => Math.max(side + 2 * gap, least) / 2
  const [across, down] = [half(extent.right - extent.left), half(extent.bottom - extent.top)]
  return { left: middle.x - across, top: middle.y - down, right: middle.x + across, bottom: middle.y + down }
}

/**
 * The outline a band along *at* also takes where it is too short on screen to find: round the stretch, at the
 * least size. None where the band is long enough to be seen as it is.
 */
export const outlineOfShortBand = (at: readonly Point[], pixel: number): Extent | null => {
  if (at.length < 2) return null
  const xs = at.map((point) => point.x)
  const ys = at.map((point) => point.y)
  const stretch = { left: Math.min(...xs), top: Math.min(...ys), right: Math.max(...xs), bottom: Math.max(...ys) }
  const long = Math.max(stretch.right - stretch.left, stretch.bottom - stretch.top)
  return long >= LEAST_MARK_PIXELS * pixel ? null : outlineOf(stretch, pixel)
}
