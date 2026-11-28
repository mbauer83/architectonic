/**
 * The graph canvas's edges keep the owner's routing rules on both published pictures: the README's
 * hero (a cluster layout's elbows) and the radial assurance graph (straight edges).
 *
 * Hard: no line through text or through a node it does not join; no bend at or right behind a head;
 * no line along another line or a label's border — two runs either keep a gap or merge into one
 * trunk. Soft: no heads landing on one another, no needless jog.
 *
 * The first routing of the hero's elbows (each edge through the orthogonal router on its own) kept
 * every label clear, but drew six or seven runs round the anchor a few units apart and brought heads
 * to it from three sides; the crowding and the heads are what the trunks fix.
 */
import { describe, expect, it } from 'vitest'
import type { Extent } from '../../../domain/layout/geometry'
import { clippedStraightPath, routedElbowPaths } from '../graphEdgeRouting'
import { edgeEndRadius } from '../graphNodeGeometry'
import { SPACING_PRESETS } from '../../composables/graphSpacingPresets'
import { courseOf, footprints, heroGraph, labelOf, radialGraph, type Ends, type Placed } from './graphRoutingFixtures'
import { badEnds, crowdedPairs, headsTogether, jogs, throughText, type DrawnEdge } from './graphRouteRules'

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

const routedHero = (cellGap: number) => {
  const { nodes, edges } = heroGraph(cellGap)
  const routed = routedElbowPaths(nodes, edges, footprints(nodes), () => HEADED_AT_TARGET, () => 'realization')
  const drawn: DrawnEdge[] = edges.map((edge, index) => ({
    ...edge, decorated: HEADED_AT_TARGET, course: courseOf(routed.get(index)?.path ?? ''),
  }))
  return { nodes, edges, routed, drawn }
}

describe.each(SPACING_PRESETS.map((preset) => [preset.label, preset.cellGap] as const))(
  'the README hero\'s elbows at %s spacing', (_, cellGap) => {
    const { nodes, edges, routed, drawn } = routedHero(cellGap)

    it('routes every edge', () => {
      expect([...routed.keys()].sort((a, b) => a - b)).toEqual(edges.map((_edge, index) => index))
    })

    it('runs through no label and no node but its own ends', () => {
      expect(throughText(drawn, labelsOf(nodes), shapesOf(nodes))).toEqual([])
    })

    it('reaches every head on a straight run, and runs along no label\'s border', () => {
      expect(badEnds(drawn, labelsOf(nodes))).toEqual([])
    })

    it('keeps a gap between runs that do not merge into one trunk', () => {
      expect(crowdedPairs(drawn)).toEqual([])
    })

    it('lands no head on another', () => {
      expect(headsTogether(drawn)).toEqual([])
    })

    it('makes no needless jog', () => {
      expect(jogs(drawn)).toEqual([])
    })

    it('is orthogonal', () => {
      for (const { course } of drawn) {
        course.slice(1).forEach((point, index) => {
          const before = course[index]
          expect(Math.abs(point.x - before.x) < 0.01 || Math.abs(point.y - before.y) < 0.01).toBe(true)
        })
      }
    })
  },
)

describe('the README hero\'s trunks', () => {
  const { edges, routed, drawn } = routedHero(1)
  const into = (target: string) => edges.flatMap((edge, index) => (edge.target === target ? [index] : []))

  it('bring the four realizations of the anchor to it as one head', () => {
    const tips = into('req').map((index) => drawn[index].course[drawn[index].course.length - 1])
    expect(tips).toHaveLength(4)
    for (const tip of tips) {
      expect(tip.x).toBeCloseTo(tips[0].x)
      expect(tip.y).toBeCloseTo(tips[0].y)
    }
  })

  it('count the dashes of a run merged at its target from that target, so merged runs dash in step', () => {
    for (const index of into('req')) {
      const course = drawn[index].course
      const length = course.slice(1).reduce((sum, point, at) =>
        sum + Math.hypot(point.x - course[at].x, point.y - course[at].y), 0)
      expect(routed.get(index)!.dashOffset).toBeCloseTo(-length)
    }
    for (const index of edges.flatMap((edge: Ends, at) => (edge.source === 'req' ? [at] : []))) {
      expect(routed.get(index)!.dashOffset).toBe(0)
    }
  })
})
