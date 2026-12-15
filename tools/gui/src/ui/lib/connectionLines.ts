/**
 * The lines a reader selects a relation by, on the diagram page (`useDiagramSvgSelection`) and in a portable
 * file's reader, which has no framework: one wiring for both, so a press on a line answers the same in each.
 *
 * A line is a drawn group of a relation the reader has a row for, and one relation's only: the first relation
 * claiming a group keeps it. A wide invisible stroke over each of its lines makes a thin line easy to press
 * (`addConnectionHitAreas`), and a press on any part of the group — its line, its arrowhead, its label — selects
 * its relation. Where the wide strokes of several lines lie under a press, the line running nearest the press is
 * chosen, not the one painted last, as the canvas picks a line (`lineNear`).
 */
import { addConnectionHitAreas } from './svgHitAreas'

/** The lines of a picture by their group, each with the relation it draws. */
export type Lines<C> = ReadonlyMap<SVGGElement, C>

/** Each drawn group in *edges* of a relation among *connections*, the first relation claiming a group keeping it. */
export const selectableLines = <C extends { readonly artifact_id: string }>(
  edges: ReadonlyMap<string, readonly Element[]>, connections: readonly C[],
): Map<SVGGElement, C> => {
  const byId = new Map(connections.map((connection) => [connection.artifact_id, connection]))
  const lines = new Map<SVGGElement, C>()
  for (const [id, drawn] of edges) {
    const connection = byId.get(id)
    if (!connection) continue
    for (const group of drawn) {
      if (isGroup(group) && !lines.has(group)) lines.set(group, connection)
    }
  }
  return lines
}

/** Whether *element* is an SVG group: asked by name, which every DOM answers alike. */
const isGroup = (element: Element | null): element is SVGGElement =>
  element instanceof SVGElement && element.localName === 'g'

const OVERLAY = '[data-stroke-overlay]'

/** How far, on screen, the press at (*x*, *y*) lies from *stroke*, sampled along it every two units or so. */
const strokeDistance = (stroke: SVGGeometryElement, x: number, y: number): number => {
  const toScreen = stroke.getScreenCTM()
  if (!toScreen || typeof stroke.getTotalLength !== 'function') return Number.POSITIVE_INFINITY
  const { a, b, c, d, e, f } = toScreen
  const length = stroke.getTotalLength()
  const samples = Math.min(400, Math.max(8, Math.ceil(length / 2)))
  return Math.min(...Array.from({ length: samples + 1 }, (_, index) => {
    const at = stroke.getPointAtLength((length * index) / samples)
    return Math.hypot(a * at.x + c * at.y + e - x, b * at.x + d * at.y + f - y)
  }))
}

/** How far, on screen, the press at (*x*, *y*) lies from the nearest of *group*'s own strokes. */
const distanceFrom = (group: SVGGElement, x: number, y: number): number => Math.min(
  ...Array.from(group.querySelectorAll<SVGGeometryElement>('path, line, polyline'))
    .filter((stroke) => !stroke.matches(OVERLAY))
    .map((stroke) => strokeDistance(stroke, x, y)),
)

/**
 * The line a press selects: *pressed*, whose group heard it, unless the press fell on a line's wide stroke where
 * other lines' lie too — then the line running nearest it. A press on a label or an arrowhead is that line's own.
 */
export const lineAt = <C>(event: MouseEvent, pressed: SVGGElement, lines: Lines<C>): SVGGElement => {
  const onAStroke = event.target instanceof Element && event.target.matches(`${OVERLAY}, path, line, polyline`)
  if (!onAStroke || typeof document.elementsFromPoint !== 'function') return pressed
  const under = new Set(document.elementsFromPoint(event.clientX, event.clientY).flatMap((element) => {
    const group = element.closest('g[data-conn-id]')
    return isGroup(group) && lines.has(group) ? [group] : []
  }))
  if (under.size < 2) return pressed
  const measured = [...under].map((group) => ({ group, distance: distanceFrom(group, event.clientX, event.clientY) }))
  const nearest = Math.min(...measured.map((one) => one.distance))
  return measured.find((one) => one.distance === nearest)?.group ?? pressed
}

/** Make each of *lines* pressable, and answer a press with the relation of the line it selects. */
export const listenToLines = <C extends { readonly artifact_id: string }>(
  lines: Lines<C>, select: (connection: C, group: SVGGElement) => void, signal?: AbortSignal,
): void => {
  for (const [group, connection] of lines) {
    addConnectionHitAreas(group)
    group.setAttribute('data-conn-id', connection.artifact_id)
    group.addEventListener('click', (event) => {
      event.stopPropagation()
      const chosen = lineAt(event, group, lines)
      select(lines.get(chosen) ?? connection, chosen)
    }, { signal })
  }
}
