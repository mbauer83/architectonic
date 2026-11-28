/**
 * Where a scratchpad's links run once the notes are at rest: round every other note and clear of each
 * frame's title, never through them.
 *
 * A link was one curve from side to side (`scratchpadLinkGeometry`), drawn whatever lay between: the
 * README's scratchpad had a link through three notes and one across a note's type label. The routes
 * come from the orthogonal router the diagram canvas and the graph explorer use, with the notes as
 * the obstacles, the frames as boxes and each frame's title as text; the corners are rounded, so a
 * link keeps the softer look that says it is a thought rather than a modelled relation.
 *
 * Routing grows faster than the pad does, so a pad past `MOST_NOTES_ROUTED` keeps its curves: a
 * thousand notes would cost seconds on every rest, and a pad that large is read by its frames.
 */
import type { Extent, Point } from '../../domain/layout/geometry'
import { pointAlong } from '../../domain/layout/orthogonal'
import { routeAll } from '../../domain/layout/routing/router'
import type { Connector } from '../../domain/layout/routing/scene'
import type { NoteBox } from './scratchpadLinkGeometry'

/** The most notes a pad has and still has its links routed. */
export const MOST_NOTES_ROUTED = 120

/** How far a rounded corner reaches back along each of its runs, at most. */
const CORNER = 10

/** A frame title's band: the label is drawn 16 in from the frame's left, its baseline 26 down, 13 px bold. */
const TITLE = { left: 16, top: 12, bottom: 31, charWidth: 7.5 }

export interface PlacedFrame {
  readonly id: string
  readonly rect: { readonly x: number; readonly y: number; readonly w: number; readonly h: number }
  readonly label: string
}

/** A routed link: the path drawn, and the point halfway along it, where a flag on the link sits. */
export interface RoutedLink {
  readonly path: string
  readonly middle: Point
}

export interface LinkEnds {
  readonly id: string
  readonly source: string
  readonly target: string
  /** Whether the link carries a decoration at its source and at its target. */
  readonly decorated: readonly [boolean, boolean]
}

/** A frame's title band, where no link runs. */
export const titleBandOf = (frame: PlacedFrame): Extent => ({
  left: frame.rect.x + TITLE.left,
  top: frame.rect.y + TITLE.top,
  right: frame.rect.x + TITLE.left + frame.label.length * TITLE.charWidth,
  bottom: frame.rect.y + TITLE.bottom,
})

/** A course as a path whose bends are rounded off by up to `CORNER`, never past half a run. */
export const roundedPath = (course: readonly Point[]): string => {
  const reach = (from: Point, to: Point, by: number): Point => {
    const length = Math.hypot(to.x - from.x, to.y - from.y)
    const t = length === 0 ? 0 : Math.min(by, length / 2) / length
    return { x: from.x + (to.x - from.x) * t, y: from.y + (to.y - from.y) * t }
  }
  const at = (point: Point) => `${point.x.toFixed(1)},${point.y.toFixed(1)}`
  const bends = course.slice(1, -1).map((bend, index) => {
    const into = reach(bend, course[index], CORNER)
    const out = reach(bend, course[index + 2], CORNER)
    return `L${at(into)} Q${at(bend)} ${at(out)}`
  })
  return [`M${at(course[0])}`, ...bends, `L${at(course[course.length - 1])}`].join(' ')
}

/**
 * Every link's route, by link id. A link the router cannot reach is absent, and so is every link of a
 * pad past `MOST_NOTES_ROUTED`: the caller draws its curve.
 */
export const routedLinkPaths = (
  notes: ReadonlyMap<string, Point>,
  links: readonly LinkEnds[],
  frames: readonly PlacedFrame[],
  box: NoteBox,
): Map<string, RoutedLink> => {
  if (notes.size > MOST_NOTES_ROUTED) return new Map()
  const elements = new Map([...notes].map(([id, at]): [string, Extent] =>
    [id, { left: at.x, top: at.y, right: at.x + box.width, bottom: at.y + box.height }]))
  const boxes = new Map(frames.filter((frame) => frame.rect.w > 0 && frame.rect.h > 0).map((frame): [string, Extent] =>
    [`frame:${frame.id}`, {
      left: frame.rect.x, top: frame.rect.y, right: frame.rect.x + frame.rect.w, bottom: frame.rect.y + frame.rect.h,
    }]))
  const text = new Map(frames.map((frame): [string, Extent] => [`title:${frame.id}`, titleBandOf(frame)]))
  const connectors: Connector[] = links
    .filter((link) => link.source !== link.target && elements.has(link.source) && elements.has(link.target))
    .map((link) => ({ key: link.id, source: link.source, target: link.target, decorated: link.decorated }))
  const { routes } = routeAll({ elements, boxes, text, fixedLines: [] }, connectors)
  return new Map([...routes].map(([key, routed]) =>
    [key, { path: roundedPath(routed.course), middle: pointAlong(routed.course, 0.5) }]))
}
