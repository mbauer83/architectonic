/**
 * The shapes a trunk takes beyond the README hero's: a bundle rising to the rows above, a member of
 * the hub's own row with something between, a side with more bundles than its corridor holds, and
 * the edges no trunk fits, which the orthogonal router draws instead.
 */
import { describe, expect, it } from 'vitest'
import type { Extent } from '../../../domain/layout/geometry'
import { routedElbowPaths } from '../graphEdgeRouting'
import { edgeEndRadius } from '../graphNodeGeometry'
import type { TrunkNode } from '../graphTrunkPlan'
import { trunkRoutes } from '../graphTrunkRouting'
import { courseOf, footprints, labelOf, type Ends, type Placed } from './graphRoutingFixtures'
import { badEnds, crowdedPairs, headsTogether, throughText, type DrawnEdge } from './graphRouteRules'

const HEADED = [false, true] as const

const row = (y: number, ids: readonly string[], step = 240): Placed[] =>
  ids.map((id, index) => ({ id, x: index * step, y, label: `Element ${id} of the picture`, type: 'REQ' }))

const trunkNodes = (nodes: readonly Placed[]): TrunkNode[] => nodes.map((node) => {
  const { radius } = footprints(nodes)(node.id)
  return { id: node.id, x: node.x, y: node.y, radius, label: labelOf(nodes, node.id) }
})

const routed = (nodes: readonly Placed[], edges: readonly Ends[], styleOf: (index: number) => string = () => 'a') => {
  const paths = routedElbowPaths(nodes, edges, footprints(nodes), () => HEADED, styleOf)
  const drawn: DrawnEdge[] = edges.map((edge, index) => ({
    ...edge, decorated: HEADED, course: courseOf(paths.get(index)?.path ?? ''),
  }))
  return { paths, drawn }
}

const labels = (nodes: readonly Placed[]): Map<string, Extent> =>
  new Map(nodes.map((node) => [node.id, labelOf(nodes, node.id)]))

const shapes = (nodes: readonly Placed[]): Map<string, Extent> => new Map(nodes.map((node) => {
  const radius = edgeEndRadius(node.anchor ?? false) - 2
  return [node.id, { left: node.x - radius, top: node.y - radius, right: node.x + radius, bottom: node.y + radius }]
}))

const keepsTheRules = (nodes: readonly Placed[], drawn: readonly DrawnEdge[]) => {
  expect(throughText(drawn, labels(nodes), shapes(nodes))).toEqual([])
  expect(badEnds(drawn, labels(nodes))).toEqual([])
  expect(crowdedPairs(drawn)).toEqual([])
  expect(headsTogether(drawn)).toEqual([])
}

describe('a bundle rising to the rows above', () => {
  // Three requirements on the first row all realized by one component two rows down: the component
  // is the hub, and its bundle leaves its top.
  const nodes = [...row(0, ['r0', 'r1', 'r2']), ...row(180, ['m0', 'm1', 'm2']), { ...row(360, ['c'])[0], x: 240 }]
  const edges = ['r0', 'r1', 'r2'].map((target) => ({ source: 'c', target }))
  const trunks = trunkRoutes(trunkNodes(nodes), edges.map((edge) => ({ ...edge, decorated: HEADED, style: 'a' })))

  it('lays every member out as a trunk from the hub\'s top', () => {
    expect([...trunks.keys()].sort()).toEqual([0, 1, 2])
    for (const route of trunks.values()) {
      expect(route.mergesAtTarget).toBe(false)
      expect(route.course[0].y).toBeLessThan(360)
      expect(route.course[0].x).toBeCloseTo(240, 0)
    }
  })

  it('meets each member at its side, not through the label below it', () => {
    for (const [index, route] of trunks) {
      const target = nodes.find((node) => node.id === edges[index].target)!
      const end = route.course[route.course.length - 1]
      expect(Math.abs(end.y - target.y)).toBeLessThan(edgeEndRadius(false))
    }
    keepsTheRules(nodes, routed(nodes, edges).drawn)
  })
})

describe('a member of the hub\'s own row with something between', () => {
  const nodes = [...row(0, ['a', 'b', 'c']), ...row(180, ['d'])]
  const edges = [{ source: 'a', target: 'c' }, { source: 'a', target: 'b' }, { source: 'a', target: 'd' }]
  const trunks = trunkRoutes(trunkNodes(nodes), edges.map((edge) => ({ ...edge, decorated: HEADED, style: 'a' })))

  it('goes round by the gap below and comes up beside the far node', () => {
    const course = trunks.get(0)!.course
    expect(Math.max(...course.map((point) => point.y))).toBeGreaterThan(0)
    expect(course[course.length - 1].y).toBeCloseTo(course[0].y, 0)
    keepsTheRules(nodes, routed(nodes, edges).drawn)
  })

  it('draws the neighbour beside it as one straight line', () => {
    expect(trunks.get(1)!.course).toHaveLength(2)
  })
})

describe('a side with more bundles than its corridor holds', () => {
  // Five looks of edge from one hub to the row below: five bundles on one side, a corridor for three.
  const nodes = [...row(0, ['l', 'hub', 'r']), ...row(180, ['d0', 'd1', 'd2', 'd3', 'd4'], 150)]
  const edges = ['d0', 'd1', 'd2', 'd3', 'd4'].map((target) => ({ source: 'hub', target }))
  const { paths, drawn } = routed(nodes, edges, (index) => `look-${index}`)

  it('still draws every edge, and none through a label', () => {
    expect([...paths.keys()].sort()).toEqual([0, 1, 2, 3, 4])
    expect(throughText(drawn, labels(nodes), shapes(nodes))).toEqual([])
  })
})

describe('an edge no trunk fits', () => {
  it('between two nodes of one layer at different heights is left to the router', () => {
    const nodes: Placed[] = [
      { id: 'a', x: 0, y: 0, label: 'First', type: 'REQ' },
      { id: 'b', x: 300, y: 30, label: 'Second', type: 'REQ' },
    ]
    const edges = [{ source: 'a', target: 'b' }]
    expect(trunkRoutes(trunkNodes(nodes), [{ ...edges[0], decorated: HEADED, style: 'a' }]).size).toBe(0)
    const { paths } = routed(nodes, edges)
    expect(paths.get(0)?.dashOffset).toBe(0)
    expect(paths.get(0)?.path).toMatch(/^M /)
  })

  it('from a node to itself, or to one not placed, is not laid out as a trunk', () => {
    const nodes = row(0, ['a'])
    const ends = [{ source: 'a', target: 'a' }, { source: 'a', target: 'ghost' }]
    const trunks = trunkRoutes(trunkNodes(nodes), ends.map((edge) => ({ ...edge, decorated: HEADED, style: 'a' })))
    expect(trunks.size).toBe(0)
    expect(routedElbowPaths(nodes, [ends[1]], footprints(nodes), () => HEADED).size).toBe(0)
  })
})
