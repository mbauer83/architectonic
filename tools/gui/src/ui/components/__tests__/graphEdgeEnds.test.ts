/**
 * A straight graph edge (force, radial) keeps the owner's routing rules on the radial assurance graph: no line
 * through text or through a node it does not join, no two edges crowding each other, no heads landing on one
 * another. A cluster's elbows are drawn centre row to centre row and are not held to these rules.
 */
import { describe, expect, it } from 'vitest'
import type { Extent } from '../../../domain/layout/geometry'
import { clippedStraightPath } from '../graphEdgeEnds'
import { edgeEndRadius } from '../graphNodeGeometry'
import { courseOf, footprints, labelOf, radialGraph, type Placed } from './graphRoutingFixtures'
import { crowdedPairs, headsTogether, throughText, type DrawnEdge } from './graphRouteRules'

const labelsOf = (nodes: readonly Placed[]): Map<string, Extent> =>
  new Map(nodes.map((node) => [node.id, labelOf(nodes, node.id)]))

const shapesOf = (nodes: readonly Placed[]): Map<string, Extent> => new Map(nodes.map((node) => {
  const radius = edgeEndRadius(node.anchor ?? false) - 2
  return [node.id, { left: node.x - radius, top: node.y - radius, right: node.x + radius, bottom: node.y + radius }]
}))

const HEADED_AT_TARGET = [false, true] as const

describe('a straight edge', () => {
  const { nodes, edges } = radialGraph()
  const footprintOf = footprints(nodes)
  const drawn: DrawnEdge[] = edges.map((edge) => {
    const src = nodes.find((one) => one.id === edge.source)!
    const tgt = nodes.find((one) => one.id === edge.target)!
    const course = courseOf(clippedStraightPath(src, tgt, footprintOf(src.id), footprintOf(tgt.id)))
    return { ...edge, decorated: HEADED_AT_TARGET, course }
  })

  it('runs through no label and no node but its own ends', () => {
    expect(throughText(drawn, labelsOf(nodes), shapesOf(nodes))).toEqual([])
  })

  it('keeps clear of every other edge, and its head clear of every other head', () => {
    expect(crowdedPairs(drawn)).toEqual([])
    expect(headsTogether(drawn)).toEqual([])
  })

  it('still starts at the shape where no label is in its way', () => {
    // Straight up from the centre: the anchor's label is below it, so the edge leaves at the ring.
    const [first] = courseOf(clippedStraightPath(nodes[0], { id: 'up', x: 0, y: -300 }, footprintOf('haz'),
      { radius: 26, label: null }))
    expect(first.y).toBeCloseTo(-edgeEndRadius(true))
  })
})
