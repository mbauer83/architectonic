import { describe, expect, it } from 'vitest'
import { useForceGraph } from './useForceGraph'

describe('the force layout edge set', () => {
  it('settles like a graph without the hidden relation until it is drawn', () => {
    const rootEdge = { source: 'root', target: 'left', connType: 'r' }
    const neighbourEdge = { source: 'left', target: 'right', connType: 'r' }
    let drawn = [rootEdge]
    const graph = useForceGraph(() => 1200, () => 800, 'force', () => drawn)
    graph.addEdge(rootEdge)
    graph.addEdge(neighbourEdge)

    const comparable = useForceGraph(() => 1200, () => 800)
    comparable.addEdge(rootEdge)
    const settle = (candidate: ReturnType<typeof useForceGraph>) => {
      candidate.nodes.value = ['root', 'left', 'right'].map((id, i) => ({
        id, label: id, type: 'X', x: 200 + i * 300, y: 400,
        vx: 0, vy: 0, expanded: false, pinned: false,
      }))
      candidate.settleForceLayout()
      return candidate.nodes.value.map(({ x, y }) => ({ x, y }))
    }

    expect(settle(graph)).toEqual(settle(comparable))
    drawn = [rootEdge, neighbourEdge]
    comparable.addEdge(neighbourEdge)
    expect(settle(graph)).toEqual(settle(comparable))
  })
})

describe('applyGroupClusterLayout', () => {
  it('spreads a multi-group population across more than one Y position', () => {
    const graph = useForceGraph(() => 1200, () => 800)
    const ids = ['alpha', 'beta', 'gamma'].flatMap((group) =>
      Array.from({ length: 6 }, (_, i) => `${group}-${i}`))
    for (const id of ids) graph.addNode({ id, label: id, type: 'X' })

    graph.applyGroupClusterLayout((id) => id.split('-')[0])

    const ys = new Set(graph.nodes.value.map((n) => n.y))
    expect(ys.size).toBeGreaterThan(1)
  })

  it('does not collapse every node onto a single horizontal line', () => {
    const graph = useForceGraph(() => 1200, () => 800)
    const ids = ['alpha', 'beta', 'gamma', 'delta'].flatMap((group) =>
      Array.from({ length: 4 }, (_, i) => `${group}-${i}`))
    for (const id of ids) graph.addNode({ id, label: id, type: 'X' })

    graph.applyGroupClusterLayout((id) => id.split('-')[0])

    const uniqueY = new Set(graph.nodes.value.map((n) => n.y))
    expect(uniqueY.size).toBeGreaterThan(1)
  })

  it('keeps a single small group\'s members near each other rather than spread the full canvas width', () => {
    const graph = useForceGraph(() => 1200, () => 800)
    for (const id of ['solo-0', 'solo-1', 'solo-2']) graph.addNode({ id, label: id, type: 'X' })

    graph.applyGroupClusterLayout(() => 'solo')

    const xs = graph.nodes.value.map((n) => n.x)
    expect(Math.max(...xs) - Math.min(...xs)).toBeLessThan(600)
  })
})

describe('applyRadialLayout', () => {
  it('positions the anchor at the reported canvas centre and rings farther nodes outward', () => {
    const graph = useForceGraph(() => 1200, () => 800)
    for (const id of ['anchor', 'near', 'far']) graph.addNode({ id, label: id, type: 'X' })

    const { cx, cy } = graph.applyRadialLayout(new Map([['anchor', 0], ['near', 1], ['far', 2]]), 150)

    expect({ cx, cy }).toEqual({ cx: 600, cy: 400 })
    const byId = new Map(graph.nodes.value.map((n) => [n.id, n]))
    expect({ x: byId.get('anchor')!.x, y: byId.get('anchor')!.y }).toEqual({ x: 600, y: 400 })
    expect(Math.hypot(byId.get('near')!.x - 600, byId.get('near')!.y - 400)).toBeCloseTo(150, 6)
    // Ring radii grow sub-linearly (spacing · Σ 0.75^k): hop 2 sits at 1.75 × spacing.
    expect(Math.hypot(byId.get('far')!.x - 600, byId.get('far')!.y - 400)).toBeCloseTo(262.5, 6)
    expect(graph.layoutMode.value).toBe('radial')
  })
})

describe('collapseNode', () => {
  const walked = () => {
    const graph = useForceGraph(() => 1200, () => 800)
    graph.addNode({ id: 'root', label: 'root', type: 'X' })
    graph.addNode({ id: 'a', label: 'a', type: 'X', addedBy: 'root' })
    graph.addNode({ id: 'b', label: 'b', type: 'X', addedBy: 'root' })
    graph.addEdge({ source: 'root', target: 'a', connType: 'r' })
    graph.addEdge({ source: 'root', target: 'b', connType: 'r' })
    graph.markExpanded('root')
    graph.addNode({ id: 'a1', label: 'a1', type: 'X', addedBy: 'a' })
    graph.addEdge({ source: 'a', target: 'a1', connType: 'r' })
    graph.markExpanded('a')
    return graph
  }
  const ids = (graph: ReturnType<typeof useForceGraph>) => graph.nodes.value.map((n) => n.id).sort()

  it('removes what the expansion added, though a neighbour nobody expanded relates to it', () => {
    const graph = walked()
    // The graph holds the relations among everything drawn, so `a1` has one to the unexpanded `b`.
    graph.addEdge({ source: 'b', target: 'a1', connType: 'r' })

    graph.collapseNode('a', 'root')

    expect(ids(graph)).toEqual(['a', 'b', 'root'])
  })

  it('keeps what another explored node also reaches', () => {
    const graph = walked()
    graph.addEdge({ source: 'root', target: 'a1', connType: 'r' })

    graph.collapseNode('a', 'root')

    expect(ids(graph)).toEqual(['a', 'a1', 'b', 'root'])
  })

  it('collapses an explored interior node from the initial multi-hop traversal', () => {
    const graph = useForceGraph(() => 1200, () => 800)
    // The initial assurance result has no addedBy markers, and all nodes before the last hop
    // are marked explored. The links describe which branches depend on the interior node.
    for (const id of ['root', 'a', 'b', 'a1', 'b1']) graph.addNode({ id, label: id, type: 'X' })
    for (const [source, target] of [['root', 'a'], ['root', 'b'], ['a', 'a1'], ['b', 'b1'], ['a1', 'b1']]) {
      graph.addEdge({ source, target, connType: 'r' })
    }
    for (const id of ['root', 'a', 'b']) graph.markExpanded(id)

    graph.collapseNode('a', 'root')

    expect(ids(graph)).toEqual(['a', 'b', 'b1', 'root'])
    expect(graph.nodes.value.find((n) => n.id === 'a')?.expanded).toBe(false)
    expect(graph.edges.value.every((edge) => edge.source !== 'a1' && edge.target !== 'a1')).toBe(true)
  })

  it('keeps the deeper part of a merged traversal reached through an explored alternate path', () => {
    const graph = walked()
    // A multi-hop merge gives every arrival the same addedBy, even below an explored interior node.
    graph.addNode({ id: 'a2', label: 'a2', type: 'X', addedBy: 'a' })
    graph.addEdge({ source: 'a1', target: 'a2', connType: 'r' })
    graph.addEdge({ source: 'b', target: 'a1', connType: 'r' })
    graph.markExpanded('a1')
    graph.markExpanded('b')

    graph.collapseNode('a', 'root')

    expect(ids(graph)).toEqual(['a', 'a1', 'a2', 'b', 'root'])
    expect(graph.nodes.value.find((n) => n.id === 'a')?.expanded).toBe(false)
  })
})
