/**
 * A radial assurance neighbourhood's geometry, rebuilt the way the canvas builds it, for the straight-edge tests.
 */
import type { Point } from '../../../domain/layout/geometry'
import { labelExtentAt, type NodeFootprint } from '../graphEdgeEnds'
import { edgeEndRadius, nodeLabelBox } from '../graphNodeGeometry'

export interface Placed { id: string; x: number; y: number; label: string; type: string; anchor?: boolean }
export interface Ends { source: string; target: string }

export const footprints = (nodes: readonly Placed[]) => (id: string): NodeFootprint => {
  const node = nodes.find((one) => one.id === id)!
  const anchor = node.anchor ?? false
  return { radius: edgeEndRadius(anchor), label: nodeLabelBox(node.label, node.type, anchor) }
}

export const labelOf = (nodes: readonly Placed[], id: string) => {
  const node = nodes.find((one) => one.id === id)!
  return labelExtentAt(node, nodeLabelBox(node.label, node.type, node.anchor ?? false))
}

/** The points of an SVG path made of `M` and `L` commands. */
export const courseOf = (path: string): Point[] => {
  const numbers = path.replace(/[ML]/g, ' ').trim().split(/\s+/).map(Number)
  return numbers.flatMap((value, index) => (index % 2 === 0 ? [{ x: value, y: numbers[index + 1] }] : []))
}

/**
 * The radial assurance graph: a hazard at the centre, its neighbours on a ring around it. Every label
 * hangs below its node, so the ring's upper nodes have their labels between them and the centre, and
 * the centre's own label lies across every edge leaving it downward.
 */
export const radialGraph = (): { nodes: Placed[]; edges: Ends[] } => {
  const ring = (index: number, count: number) => {
    const angle = -Math.PI / 2 + (index / count) * Math.PI * 2
    return { x: Math.round(Math.cos(angle) * 180), y: Math.round(Math.sin(angle) * 180) }
  }
  const nodes: Placed[] = [
    {
      id: 'haz', x: 0, y: 0, type: 'HAZ', anchor: true,
      label: 'Renderer processes an untrusted PUML body with the server\'s authority',
    },
    ...Array.from({ length: 8 }, (_, index) => ({
      id: `n${index}`, ...ring(index, 8), label: 'The body check passes a spelling it does not name', type: 'FMD',
    })),
  ]
  const edges = nodes.slice(1).map((node, index) =>
    (index < 5 ? { source: node.id, target: 'haz' } : { source: 'haz', target: node.id }))
  return { nodes, edges }
}
