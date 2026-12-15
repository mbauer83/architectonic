/**
 * Where a graph canvas's straight edge starts and ends, so that it does not run through a node's label.
 *
 * Every label hangs below its node: an edge drawn centre to centre and leaving a node downward ran through that
 * node's own label, and one arriving from below ran through the target's. A straight edge (force, radial) now stops
 * where it leaves its end's footprint — the node's shape and its label together. A cluster's elbows are drawn
 * centre row to centre row (`edgePathFor`), as they were.
 *
 * Generic by contract, like the canvas: nodes and edges are positions and ids, nothing more.
 */
import type { Extent, Point } from '../../domain/layout/geometry'
import { clippedSpan } from '../../domain/layout/geometry'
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
