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
import { LINE_CLEARANCE } from '../../domain/layout/routeQuality'
import { grownBy, ontoTheCircle, type TrunkNode } from './graphTrunkPlan'
import { trunkRoutes } from './graphTrunkRouting'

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

/** A course as an SVG path. */
const pathOf = (course: readonly Point[]): string =>
  course.map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x.toFixed(2)} ${point.y.toFixed(2)}`).join(' ')

/** A routed edge: its path, and where its dash pattern is counted from. */
export interface RoutedEdge {
  readonly path: string
  /**
   * The dash offset that counts the pattern from the end where the edge's bundle merges: runs that
   * coincide then dash in step and read as one line rather than a denser one.
   */
  readonly dashOffset: number
}

const lengthOf = (course: readonly Point[]): number =>
  course.slice(1).reduce((sum, point, index) =>
    sum + Math.hypot(point.x - course[index].x, point.y - course[index].y), 0)

/**
 * Every edge's orthogonal route, by its index in *edges*. The edges that fit a layered picture are
 * drawn as trunks and branches (`graphTrunkRouting`): a node's edges of one look and one direction
 * leave it as one run and branch near their other ends. The rest are routed one by one by the
 * orthogonal router, through a scene whose elements are the nodes' shapes, whose text is their labels
 * and whose fixed lines are the trunks. An edge neither reaches, or one whose end is not placed, is
 * absent: the caller draws its own line for it.
 */
export const routedElbowPaths = (
  nodes: readonly PlacedNode[],
  edges: readonly EdgeEnds[],
  footprintOf: (id: string) => NodeFootprint,
  decoratedOf: (index: number) => readonly [boolean, boolean],
  styleOf: (index: number) => string = () => '',
): Map<number, RoutedEdge> => {
  const trunkNodes: TrunkNode[] = nodes.map((node) => {
    const { radius, label } = footprintOf(node.id)
    return { id: node.id, x: node.x, y: node.y, radius, label: label ? labelExtentAt(node, label) : null }
  })
  const trunks = trunkRoutes(trunkNodes, edges.map((edge, index) => ({
    source: edge.source, target: edge.target, decorated: decoratedOf(index), style: styleOf(index),
  })))
  const answer = new Map<number, RoutedEdge>([...trunks].map(([index, route]) => [index, {
    path: pathOf(route.course), dashOffset: route.mergesAtTarget ? -lengthOf(route.course) : 0,
  }]))
  const elements = new Map<string, Extent>()
  const text = new Map<string, Extent>()
  for (const node of trunkNodes) {
    elements.set(node.id, {
      left: node.x - node.radius, top: node.y - node.radius, right: node.x + node.radius, bottom: node.y + node.radius,
    })
    // Grown by the clearance two lines keep, so a line routed on its own does not run along a label's edge.
    if (node.label) text.set(node.id, grownBy(node.label, LINE_CLEARANCE))
  }
  const scene: RoutingScene = {
    elements, boxes: new Map(), text, fixedLines: [...trunks.values()].map((route) => route.course),
  }
  const connectors: Connector[] = edges.flatMap((edge, index) =>
    !trunks.has(index) && elements.has(edge.source) && elements.has(edge.target)
      ? [{
        key: String(index).padStart(6, '0'), source: edge.source, target: edge.target, decorated: decoratedOf(index),
      }]
      : [])
  if (connectors.length === 0) return answer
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
  for (const [key, routed] of routes) {
    const edge = edges[Number(key)]
    answer.set(Number(key), { path: pathOf(attached(routed.course, edge.source, edge.target)), dashOffset: 0 })
  }
  return answer
}
