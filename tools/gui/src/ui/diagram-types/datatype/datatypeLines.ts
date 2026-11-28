/**
 * Shaping a data-type picture's lines by hand (DT-28, as B107 shapes ArchiMate's): a relation's label dragged along
 * its line, the text at an end — a multiplicity, a role — dragged about its end, and a segment of the selected
 * relation moved sideways. Each is one layout step stating the line's whole route, built on the route its layout
 * states (`DiagramDrawnLine.route`), so what was stated before stays. What the server drew is the reference: the
 * course, the label and the end texts come from the session's picture, never read again here.
 *
 * A label stays on its line and an end's text by its end: neither is set further than `REACH` from where its line
 * or its end puts it (the layout block refuses an end's text further away). Moving a segment is the canvas's own
 * route edit (`segmentMoved`, `tidiedRoute`), the run out of a decorated end kept.
 */
import { type PictureBox, type PictureReading, boxContains } from '../../../domain/canvasPicture'
import type { Point } from '../../../domain/layout/geometry'
import type { Route } from '../../../domain/layout/orthogonal'
import {
  labelAnchoredAt, labelCentre, portNear, segmentMoved, tidiedRoute,
} from '../../../domain/layout/canvasRouteEdits'
import type { DiagramDrawnLine } from '../../../domain/schemas/diagramParts'
import type {
  CanvasGesture, CanvasSession, GestureAt, GestureMark, PicturePoint,
} from '../../lib/structureCanvases'

/** How far a label may be set from its line, and an end's text from where its end puts it. */
export const REACH = 40

/** A jog shorter than this is straightened when a segment is let go. */
const JOG = 4

/** How near a segment a press takes it. */
const NEAR = 4

type Extent = NonNullable<DiagramDrawnLine['label']>

const boxOf = (extent: Extent): PictureBox =>
  ({ x: extent.left, y: extent.top, width: extent.right - extent.left, height: extent.bottom - extent.top })

const kept = (value: number): number => Math.round(Math.max(-REACH, Math.min(REACH, value)))

/** The route `line`'s layout states, its unstated parts left out; none where it states none. */
const statedOf = ({ route }: DiagramDrawnLine): Route | undefined => (route === null ? undefined : {
  ...(route.from ? { from: route.from } : {}), ...(route.to ? { to: route.to } : {}),
  ...(route.via ? { via: route.via } : {}), ...(route.label ? { label: route.label } : {}),
  ...(route.from_text ? { from_text: route.from_text } : {}), ...(route.to_text ? { to_text: route.to_text } : {}),
})

/** The route a step states for `line`: what its layout states, with `change` over it. */
const restated = (line: DiagramDrawnLine, change: Route): Route => ({ ...statedOf(line), ...change })

const routeStep = (line: DiagramDrawnLine, says: string, route: Route, marks: readonly GestureMark[]): GestureAt =>
  ({ says, marks,
    release: { commands: [], layout: { kind: 'place', elements: {}, relations: { [line.key]: route } } } })

/** Dragging `line`'s label from `start`: anchored along the line, never further than `REACH` from it. */
const labelDrag = (line: DiagramDrawnLine, label: Extent, start: PicturePoint): CanvasGesture => {
  const course = line.course
  const anchor = statedOf(line)?.label ?? labelAnchoredAt(course, { x: (label.left + label.right) / 2,
    y: (label.top + label.bottom) / 2 })
  const from = labelCentre(course, anchor)
  return {
    over: (_where, at): GestureAt => {
      const wanted = labelAnchoredAt(course, { x: from.x + at.x - start.x, y: from.y + at.y - start.y })
      const placed = { ...wanted, dx: kept(wanted.dx), dy: kept(wanted.dy) }
      const centre = labelCentre(course, placed)
      const [width, height] = [label.right - label.left, label.bottom - label.top]
      return routeStep(line, 'Move the label', restated(line, { label: placed }),
        [{ box: { x: centre.x - width / 2, y: centre.y - height / 2, width, height }, tone: 'zone' }])
    },
  }
}

/** Dragging the text at `line`'s `end` (0: its source, 1: its target) about that end. */
const endTextDrag = (line: DiagramDrawnLine, end: 0 | 1, text: Extent, start: PicturePoint): CanvasGesture => {
  const key = end === 0 ? 'from_text' : 'to_text'
  const was = statedOf(line)?.[key] ?? { dx: 0, dy: 0 }
  return {
    over: (_where, at): GestureAt => {
      const offset = { dx: kept(was.dx + at.x - start.x), dy: kept(was.dy + at.y - start.y) }
      const box = boxOf(text)
      return routeStep(line, 'Move the text at its end', restated(line, { [key]: offset }),
        [{ box: { ...box, x: box.x + offset.dx - was.dx, y: box.y + offset.dy - was.dy }, tone: 'zone' }])
    },
  }
}

const near = (from: Point, to: Point, at: PicturePoint): boolean =>
  boxContains({ x: Math.min(from.x, to.x) - NEAR, y: Math.min(from.y, to.y) - NEAR,
    width: Math.abs(to.x - from.x) + 2 * NEAR, height: Math.abs(to.y - from.y) + 2 * NEAR }, at.x, at.y)

/** Moving the segment `index` of `line`, whose ends are drawn at `ends`, sideways with the pointer. */
const segmentDrag = (
  line: DiagramDrawnLine, index: number, ends: readonly [PictureBox, PictureBox],
): CanvasGesture => {
  const course = line.course
  const extentOf = (box: PictureBox) => ({ left: box.x, top: box.y, right: box.x + box.width,
    bottom: box.y + box.height })
  const routed = { key: line.key, course, sourcePort: portNear(extentOf(ends[0]), course[0]),
    targetPort: portNear(extentOf(ends[1]), course[course.length - 1]) }
  const decorated: readonly [boolean, boolean] = [line.decorated[0] ?? false, line.decorated[1] ?? false]
  const level = Math.abs(course[index].y - course[index + 1].y) < 0.5
  return {
    cursor: level ? 'ns-resize' : 'ew-resize',
    over: (_where, at): GestureAt => {
      const moved = segmentMoved(routed, decorated, index, level ? at.y : at.x)
      const route = tidiedRoute(moved, routed, JOG, statedOf(line))
      return routeStep(line, 'Move the line', restated(line, route), moved.slice(1).map((point, step) =>
        ({ line: { x1: moved[step].x, y1: moved[step].y, x2: point.x, y2: point.y }, tone: 'ghost' as const })))
    },
  }
}

/**
 * The line drag a press at `at` starts: on a label or an end's text, on any line; on a segment, only of a selected
 * relation, so a click on a line still selects it. Null where none.
 */
export const linePressAt = (
  at: PicturePoint, reading: PictureReading, session: CanvasSession, selected: readonly string[],
): CanvasGesture | null => {
  const lines = session.lines ?? []
  for (const line of lines) {
    if (line.label && boxContains(boxOf(line.label), at.x, at.y)) return labelDrag(line, line.label, at)
    const end = line.ends.findIndex((text) => text !== null && boxContains(boxOf(text), at.x, at.y))
    const text = line.ends[end]
    if ((end === 0 || end === 1) && text) return endTextDrag(line, end, text, at)
  }
  const line = lines.find((one) => selected.includes(one.key))
  const link = line ? session.content.links.find((one) => one.id === line.key) : undefined
  const boxOfNode = (node: string | undefined) => reading.places.find((place) => place.node === node)?.box
  const [source, target] = [boxOfNode(link?.source), boxOfNode(link?.target)]
  const index = line ? line.course.slice(1).findIndex((point, step) => near(line.course[step], point, at)) : -1
  return line && source && target && index >= 0 ? segmentDrag(line, index, [source, target]) : null
}
