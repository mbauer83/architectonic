// @vitest-environment jsdom
//
// The flow a graph canvas draws for a reading: a path per reached edge, along the edge's own course, in
// the product's flow classes, and counted from where the edge's own dashes are so a shared run is in step.

import { describe, expect, it } from 'vitest'
import { createApp, h, nextTick, ref } from 'vue'
import type { GraphEdge } from '../../composables/useForceGraph'
import type { EdgeFlow } from '../GraphCanvas.helpers'
import GraphCanvasFlows from '../GraphCanvasFlows.vue'

const EDGES: GraphEdge[] = [
  { source: 'A', target: 'B', connType: 'serves' },
  { source: 'A', target: 'C', connType: 'serves' },
  { source: 'C', target: 'D', connType: 'relates' },
]
const pathOf = (edge: GraphEdge) => `M ${edge.source} L ${edge.target}`

const mount = (initial: ReadonlyMap<GraphEdge, EdgeFlow>, startOf: (index: number) => number = () => 0) => {
  const host = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  document.body.appendChild(host)
  const flowing = ref(initial)
  createApp({
    render: () => h(GraphCanvasFlows, {
      edges: EDGES, flowOf: (edge: GraphEdge) => flowing.value.get(edge) ?? null, pathOf, startOf,
    }),
  }).mount(host)
  const paths = () => [...host.querySelectorAll<SVGPathElement>('path.reading-flow')]
  return { host, flowing, paths }
}

describe('the flow on a graph canvas', () => {
  it('draws nothing where no edge flows', () => {
    expect(mount(new Map()).host.querySelector('.graph-flows')).toBeNull()
  })

  it('draws a path along each flowing edge, travelling or pulsing, and none for the rest', () => {
    const { paths } = mount(new Map<GraphEdge, EdgeFlow>([[EDGES[0], 'travel'], [EDGES[2], 'pulse']]))
    expect(paths().map((path) => [path.getAttribute('d'), path.classList.contains('reading-flow--pulse')]))
      .toEqual([['M A L B', false], ['M C L D', true]])
    expect(paths().map((path) => [path.getAttribute('data-source'), path.getAttribute('data-target')]))
      .toEqual([['A', 'B'], ['C', 'D']])
  })

  it('counts each flow from where its edge\'s dashes start, so a shared run is in step', () => {
    const { paths } = mount(
      new Map<GraphEdge, EdgeFlow>([[EDGES[0], 'travel'], [EDGES[1], 'travel']]), (index) => [-40, -72.5, 0][index],
    )
    expect(paths().map((path) => path.style.getPropertyValue('--reading-flow-start'))).toEqual(['-40px', '-72.5px'])
  })

  it('restarts every flow together when one joins, so none runs behind', async () => {
    const { host, flowing, paths } = mount(new Map<GraphEdge, EdgeFlow>([[EDGES[0], 'travel']]))
    const [first] = paths()
    const layer = host.querySelector('.graph-flows')

    flowing.value = new Map<GraphEdge, EdgeFlow>([[EDGES[0], 'travel'], [EDGES[1], 'travel']])
    await nextTick()

    expect(paths()).toHaveLength(2)
    expect(host.querySelector('.graph-flows')).not.toBe(layer)
    expect(paths()[0]).not.toBe(first)
  })
})
