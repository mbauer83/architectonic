/**
 * No edge of the graph canvas runs through a node's label (owner's routing rule: never a line through
 * text). The README's first picture, a cluster layout, had an anchor's edges through three labels;
 * the assurance graph's radial layout had its edges through the labels of the nodes they joined.
 */
import { describe, expect, it } from 'vitest'
import type { Extent, Point } from '../../../domain/layout/geometry'
import { runsThroughText } from '../../../domain/layout/routeQuality'
import { clippedStraightPath, labelExtentAt, routedElbowPaths, type NodeFootprint } from '../graphEdgeRouting'
import { edgeEndRadius, nodeLabelBox } from '../graphNodeGeometry'

interface Placed { id: string; x: number; y: number; label: string; type: string; anchor?: boolean }

const footprints = (nodes: readonly Placed[]) => (id: string): NodeFootprint => {
  const node = nodes.find((one) => one.id === id)!
  return { radius: edgeEndRadius(node.anchor ?? false), label: nodeLabelBox(node.label, node.type, node.anchor ?? false) }
}

const courseOf = (path: string): Point[] => {
  const numbers = path.replace(/[ML]/g, ' ').trim().split(/\s+/).map(Number)
  return numbers.flatMap((value, index) => (index % 2 === 0 ? [{ x: value, y: numbers[index + 1] }] : []))
}

const labelOf = (nodes: readonly Placed[], id: string): Extent => {
  const node = nodes.find((one) => one.id === id)!
  return labelExtentAt(node, nodeLabelBox(node.label, node.type, node.anchor ?? false))
}

describe('a straight edge', () => {
  // The radial assurance graph: a hazard at the centre, its neighbours on a ring around it. Every label
  // hangs below its node, so the ring's upper nodes have their labels between them and the centre, and
  // the centre's own label lies across every edge leaving it downward.
  const ring = (index: number, count: number) => {
    const angle = -Math.PI / 2 + (index / count) * Math.PI * 2
    return { x: Math.round(Math.cos(angle) * 180), y: Math.round(Math.sin(angle) * 180) }
  }
  const nodes: Placed[] = [
    { id: 'haz', x: 0, y: 0, label: 'Renderer processes an untrusted PUML body with the server\'s authority', type: 'HAZ', anchor: true },
    ...Array.from({ length: 8 }, (_, index) => ({
      id: `n${index}`, ...ring(index, 8), label: 'The body check passes a spelling it does not name', type: 'FMD',
    })),
  ]
  const edges = nodes.slice(1).map((node, index) => (index < 5 ? { source: node.id, target: 'haz' } : { source: 'haz', target: node.id }))

  it('runs through the label of neither node it joins', () => {
    const footprintOf = footprints(nodes)
    for (const edge of edges) {
      const src = nodes.find((one) => one.id === edge.source)!
      const tgt = nodes.find((one) => one.id === edge.target)!
      const course = courseOf(clippedStraightPath(src, tgt, footprintOf(src.id), footprintOf(tgt.id)))
      expect(runsThroughText(course, labelOf(nodes, edge.source)), `${edge.source} → ${edge.target}`).toBe(false)
      expect(runsThroughText(course, labelOf(nodes, edge.target)), `${edge.source} → ${edge.target}`).toBe(false)
    }
  })

  it('still starts at the shape where no label is in its way', () => {
    // Straight up from the centre: the anchor's label is below it, so the edge leaves at the ring.
    const [first] = courseOf(clippedStraightPath(nodes[0], { id: 'up', x: 0, y: -300 }, footprints(nodes)('haz'),
      { radius: 26, label: null }))
    expect(first.y).toBeCloseTo(-edgeEndRadius(true))
  })
})

describe('a cluster\'s elbows', () => {
  // The README's hero: the anchor requirement on the first row between two outcomes, three nodes on the
  // second row, a capability on the third, and an interface and a component below — whose relations to
  // the anchor were drawn straight up through the middle outcome's node and label.
  const nodes: Placed[] = [
    { id: 'out1', x: -240, y: 0, label: 'Reduced Planning & Governance Overhead', type: 'OUT' },
    { id: 'req', x: 0, y: 0, label: 'Tool Interfaces: MCP, CLI, REST', type: 'REQ', anchor: true },
    { id: 'out2', x: 240, y: 0, label: 'AI-Generated Changes Require Fewer Architecture-Drift Corrections', type: 'OUT' },
    { id: 'out3', x: -240, y: 150, label: 'Requirements Traceable to Realized Components', type: 'OUT' },
    { id: 'out4', x: 0, y: 150, label: 'AI Agents Efficiently Discover and Safely Author Architecture Artifacts', type: 'OUT' },
    { id: 'pri', x: 240, y: 150, label: 'Shared Semantics and Controls Across Human and Agent Interfaces', type: 'PRI' },
    { id: 'cap', x: 0, y: 375, label: 'Agent-Native Architecture Collaboration', type: 'CAP' },
    { id: 'aif', x: -105, y: 585, label: 'REST Interface', type: 'AIF' },
    { id: 'app', x: 105, y: 585, label: 'Architecture MCP Endpoint Adapter', type: 'APP', anchor: true },
    { id: 'cmd', x: -105, y: 708, label: 'Repository Command Service', type: 'APP' },
  ]
  const edges = [
    { source: 'out1', target: 'req' }, { source: 'req', target: 'out2' },
    { source: 'out1', target: 'out3' }, { source: 'req', target: 'out4' }, { source: 'out2', target: 'pri' },
    { source: 'aif', target: 'req' }, { source: 'app', target: 'req' }, { source: 'cap', target: 'out4' },
    { source: 'aif', target: 'cap' }, { source: 'cmd', target: 'aif' },
  ]
  const paths = routedElbowPaths(nodes, edges, footprints(nodes), () => [false, true])

  it('routes every edge', () => {
    expect([...paths.keys()].sort((a, b) => a - b)).toEqual(edges.map((_, index) => index))
  })

  it('runs through no label and no node but its own ends', () => {
    for (const [index, path] of paths) {
      const course = courseOf(path)
      const edge = edges[index]
      for (const node of nodes) {
        expect(runsThroughText(course, labelOf(nodes, node.id)), `${edge.source} → ${edge.target} over ${node.id}'s label`)
          .toBe(false)
        if (node.id === edge.source || node.id === edge.target) continue
        const shape = { left: node.x - 24, top: node.y - 24, right: node.x + 24, bottom: node.y + 24 }
        expect(runsThroughText(course, shape), `${edge.source} → ${edge.target} over ${node.id}`).toBe(false)
      }
    }
  })

  it('is orthogonal', () => {
    for (const path of paths.values()) {
      const course = courseOf(path)
      course.slice(1).forEach((point, index) => {
        const before = course[index]
        expect(Math.abs(point.x - before.x) < 0.01 || Math.abs(point.y - before.y) < 0.01).toBe(true)
      })
    }
  })
})
