/**
 * Where a graph canvas's edges run, so that none runs through a node's label.
 *
 * Edges were drawn centre to centre beneath the nodes, and every label sits below its node: an edge
 * leaving a node downward ran through that node's own label, an edge arriving from below ran through
 * the target's, and a cluster elbow turning at the midpoint between two rows ran through whatever was
 * drawn there — the README's first picture had its anchor's edges through three labels.
 *
 * Two answers, by how the picture is laid out:
 * - a straight edge (force, radial) stops where it leaves its end's footprint — the node's shape and
 *   its label together — so it starts below a label it would otherwise cross;
 * - a cluster's elbows are routed by the product's orthogonal router (`domain/layout/routing`), the
 *   one the diagram canvas routes with: nodes are the obstacles, labels are text no line enters, and
 *   a decorated end arrives on a straight run.
 *
 * Generic by contract, like the canvas: nodes and edges are positions and ids, nothing more.
 */
import type { Extent, Point } from '../../domain/layout/geometry'
import { clippedSpan } from '../../domain/layout/geometry'
import { routeAll } from '../../domain/layout/routing/router'
import type { Connector, RoutingScene } from '../../domain/layout/routing/scene'
import type { NodeLabelBox } from './graphNodeGeometry'

/** What an edge's end has to clear: the node's shape, as a radius, and its label, relative to its centre. */
export interface NodeFootprint {
  readonly radius: number
  readonly label: NodeLabelBox | null
}

interface PlacedNode {
  readonly id: string
  readonly x: number
  readonly y: number
}

interface EdgeEnds {
  readonly source: string
  readonly target: string
}

/** A label box where *node* is. */
export const labelExtentAt = (node: PlacedNode, label: NodeLabelBox): Extent => ({
  left: node.x + label.x,
  top: node.y + label.y,
  right: node.x + label.x + label.width,
  bottom: node.y + label.y + label.height,
})

/** The clear air kept between an edge's end and the label it stops beside. */
const LABEL_GAP = 3

/**
 * The fraction of *from* → *to* an end at *from* takes up: its shape's radius, or as far as the segment
 * runs inside its label, whichever is further.
 */
const endFraction = (from: PlacedNode, to: Point, footprint: NodeFootprint, length: number): number => {
  const shape = footprint.radius / length
  if (!footprint.label) return shape
  const inside = clippedSpan(labelExtentAt(from, footprint.label), from, to)
  return inside ? Math.max(shape, inside[1] + LABEL_GAP / length) : shape
}

/**
 * A straight edge between two placed nodes, stopped where it leaves each end's footprint. Overlapping
 * footprints leave no room for either decoration and keep the honest centre-to-centre line.
 */
export const clippedStraightPath = (
  src: PlacedNode, tgt: PlacedNode, sourceEnd: NodeFootprint, targetEnd: NodeFootprint,
): string => {
  const dx = tgt.x - src.x
  const dy = tgt.y - src.y
  const length = Math.hypot(dx, dy)
  if (length === 0) return `M ${src.x} ${src.y} L ${tgt.x} ${tgt.y}`
  const start = endFraction(src, tgt, sourceEnd, length)
  const end = 1 - endFraction(tgt, src, targetEnd, length)
  if (end <= start) return `M ${src.x} ${src.y} L ${tgt.x} ${tgt.y}`
  const at = (t: number) => `${(src.x + dx * t).toFixed(2)} ${(src.y + dy * t).toFixed(2)}`
  return `M ${at(start)} L ${at(end)}`
}

/**
 * *end* moved along its run from *next* until it meets the round node at *centre*: the router attaches
 * a line to the side of the square a node occupies, which off the side's middle is short of the circle
 * drawn inside it, and a line would end in the air beside its node.
 */
const ontoTheCircle = (end: Point, next: Point, centre: Point, radius: number): Point => {
  const level = Math.abs(end.y - next.y) < 0.01
  const across = level ? end.y - centre.y : end.x - centre.x
  if (Math.abs(across) >= radius) return end
  const along = Math.sqrt(radius * radius - across * across)
  return level
    ? { x: centre.x + Math.sign(next.x - centre.x) * along, y: end.y }
    : { x: end.x, y: centre.y + Math.sign(next.y - centre.y) * along }
}

/** A course as an SVG path. */
const pathOf = (course: readonly Point[]): string =>
  course.map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x.toFixed(2)} ${point.y.toFixed(2)}`).join(' ')

/**
 * Every edge's orthogonal route, by its index in *edges*, through a scene whose elements are the nodes'
 * shapes and whose text is their labels. An edge the router cannot reach, or one whose end is not
 * placed, is absent: the caller draws its own line for it.
 */
export const routedElbowPaths = (
  nodes: readonly PlacedNode[],
  edges: readonly EdgeEnds[],
  footprintOf: (id: string) => NodeFootprint,
  decoratedOf: (index: number) => readonly [boolean, boolean],
): Map<number, string> => {
  const elements = new Map<string, Extent>()
  const text = new Map<string, Extent>()
  for (const node of nodes) {
    const { radius, label } = footprintOf(node.id)
    elements.set(node.id, {
      left: node.x - radius, top: node.y - radius, right: node.x + radius, bottom: node.y + radius,
    })
    if (label) text.set(node.id, labelExtentAt(node, label))
  }
  const scene: RoutingScene = { elements, boxes: new Map(), text, fixedLines: [] }
  const connectors: Connector[] = edges.flatMap((edge, index) =>
    elements.has(edge.source) && elements.has(edge.target)
      ? [{
        key: String(index).padStart(6, '0'), source: edge.source, target: edge.target, decorated: decoratedOf(index),
      }]
      : [])
  const { routes } = routeAll(scene, connectors)
  const placed = new Map(nodes.map((node) => [node.id, node]))
  const attached = (course: readonly Point[], source: string, target: string): Point[] => {
    const [first, second] = [course[0], course[1]]
    const [last, before] = [course[course.length - 1], course[course.length - 2]]
    const from = placed.get(source)
    const to = placed.get(target)
    if (!from || !to || course.length < 2) return [...course]
    return [
      ontoTheCircle(first, second, from, footprintOf(source).radius),
      ...course.slice(1, -1),
      ontoTheCircle(last, before, to, footprintOf(target).radius),
    ]
  }
  return new Map([...routes].map(([key, routed]) => {
    const edge = edges[Number(key)]
    return [Number(key), pathOf(attached(routed.course, edge.source, edge.target))]
  }))
}
