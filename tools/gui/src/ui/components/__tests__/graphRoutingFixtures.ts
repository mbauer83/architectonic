/**
 * The two published graph pictures' geometry, rebuilt the way the canvas builds it, for the routing
 * tests: the README's hero (a viewpoint execution laid out in domain bands) and a radial assurance
 * neighbourhood.
 *
 * The hero is laid out by the real banded cluster layout, not by hand: a hand-placed copy stops
 * describing the picture the moment the layout changes, which is how a routing that read well on
 * the copy drew six elbows a few pixels apart on the real one.
 */
import type { Point } from '../../../domain/layout/geometry'
import type { GraphNode } from '../../composables/useForceGraph'
import { buildClusterBoxes, layoutBandedClusters } from '../../composables/useForceGraphLayout'
import { domainBandPlacement } from '../../views/GraphExploreView.helpers'
import { labelExtentAt, type NodeFootprint } from '../graphEdgeRouting'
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

const HERO_ENTITIES: readonly (readonly [string, string, string, string])[] = [
  ['req', 'REQ', 'Tool Interfaces: MCP, CLI, REST', 'motivation'],
  ['out-overhead', 'OUT', 'Reduced Planning & Governance Overhead', 'motivation'],
  ['out-drift', 'OUT', 'AI-Generated Changes Require Fewer Architecture-Drift Corrections', 'motivation'],
  ['out-traceable', 'OUT', 'Requirements Traceable to Realized Components', 'motivation'],
  ['out-agents', 'OUT', 'AI Agents Efficiently Discover and Safely Author Architecture Artifacts', 'motivation'],
  ['pri', 'PRI', 'Shared Semantics and Controls Across Human and Agent Interfaces', 'motivation'],
  ['cap', 'CAP', 'Agent-Native Architecture Collaboration', 'strategy'],
  ['aif', 'AIF', 'REST Interface', 'application'],
  ['app-mcp', 'APP', 'Architecture MCP Endpoint Adapter', 'application'],
  ['app-cli', 'APP', 'Repository Command Line', 'application'],
]

/**
 * The README's first picture: the intent-to-implementation viewpoint anchored on the tool-interfaces
 * requirement. Every one of its nine realizations touches the anchor — five leave it for the
 * outcomes and the principle, four arrive from the capability and the application layer — and each
 * carries its head at the target.
 */
export const heroGraph = (cellGap = 1): { nodes: Placed[]; edges: Ends[] } => {
  const graphNodes: GraphNode[] = HERO_ENTITIES.map(([id, type, label, domain]) => ({
    id, type, label, domain, x: 0, y: 0, vx: 0, vy: 0, expanded: false, pinned: false,
  }))
  const domainOf = new Map(HERO_ENTITIES.map(([id, , , domain]) => [id, domain]))
  const anchors = new Set(['req'])
  const boxes = buildClusterBoxes(graphNodes, (id) => domainOf.get(id)!, anchors, cellGap)
  const { posMap } = layoutBandedClusters(boxes, 1200, 800, domainBandPlacement, anchors)
  const nodes = graphNodes.map((node) => ({
    id: node.id, type: node.type, label: node.label, anchor: anchors.has(node.id), ...posMap.get(node.id)!,
  }))
  const edges: Ends[] = [
    ...['out-overhead', 'out-drift', 'out-traceable', 'out-agents', 'pri'].map((target) => ({ source: 'req', target })),
    ...['cap', 'aif', 'app-mcp', 'app-cli'].map((source) => ({ source, target: 'req' })),
  ]
  return { nodes, edges }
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
