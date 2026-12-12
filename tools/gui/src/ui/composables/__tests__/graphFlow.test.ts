// @vitest-environment jsdom
//
// A graph explorer's reading: the flow along what the selected node reaches over the edges drawn. The
// walk, the reach and the toggle are the diagram reader's (`reading.test.ts`); this holds what a graph
// adds — edges named by their place, a direction asked of the surface, and nothing read without a selection.

import { Effect } from 'effect'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, ref } from 'vue'
import type { GraphEdge } from '../useForceGraph'
import { STORAGE_KEYS } from '../../lib/applicationStorage'
import { useGraphFlow } from '../useGraphFlow'
import { useRelationDirections } from '../useRelationDirections'

const edge = (source: string, target: string, connType = 'serves'): GraphEdge => ({ source, target, connType })
const ROOT_A = edge('root', 'a')
const A_B = edge('a', 'b')
const ROOT_C = edge('root', 'c', 'relates')
const X_Y = edge('x', 'y')

const surface = (selected: string | null) => {
  const selectedId = ref(selected)
  const edges = ref<readonly GraphEdge[]>([ROOT_A, A_B, ROOT_C, X_Y])
  let api!: ReturnType<typeof useGraphFlow>
  createApp(defineComponent({
    setup() {
      api = useGraphFlow({ selectedId, edges, directedOf: (one) => one.connType !== 'relates' })
      return () => null
    },
  })).mount(document.createElement('div'))
  const flowOf = () => edges.value.map((one) => api.edgeFlow(one))
  return { ...api, selectedId, edges, flowOf }
}

beforeEach(() => {
  localStorage.clear()
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: false, media: query, addEventListener: () => {}, removeEventListener: () => {},
  }))
})

describe('a graph explorer\'s flow', () => {
  it('shows nothing until the toggle is on, and offers its controls only with a selection', () => {
    const graph = surface('root')
    expect(graph.flowOf()).toEqual([null, null, null, null])
    expect(graph.controls.value).toEqual({ reach: { incoming: 1, outgoing: 1 }, flowOn: false })

    graph.selectedId.value = null
    expect(graph.controls.value).toBeNull()
  })

  it('offers no controls and draws no flow under reduced motion, whatever was remembered', () => {
    localStorage.setItem(STORAGE_KEYS.readingFlow, '1')
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: query.includes('prefers-reduced-motion: reduce'),
      media: query, addEventListener: () => {}, removeEventListener: () => {},
    }))
    const graph = surface('root')

    expect(graph.controls.value).toBeNull()
    expect(graph.flowOf()).toEqual([null, null, null, null])
  })

  it('travels along the directed edges the selection reaches and pulses along an undirected one', () => {
    const graph = surface('root')
    graph.toggleFlow()
    expect(graph.flowOf()).toEqual(['travel', null, 'pulse', null])
  })

  it('follows the reach, the selection, and the edges the picture draws', () => {
    const graph = surface('root')
    graph.toggleFlow()
    graph.setReach({ incoming: 0, outgoing: 2 })
    expect(graph.flowOf()).toEqual(['travel', 'travel', 'pulse', null])

    graph.selectedId.value = 'x'
    expect(graph.flowOf()).toEqual([null, null, null, 'travel'])

    graph.selectedId.value = 'root'
    graph.edges.value = [A_B, X_Y]
    expect(graph.flowOf()).toEqual([null, null])

    graph.selectedId.value = null
    expect(graph.edges.value.map((one) => graph.edgeFlow(one))).toEqual([null, null])
  })
})

describe('which relationship types have a direction', () => {
  it('reads the symmetric types from the authoring catalogue, and reads every type as directed until it arrives', async () => {
    const getWriteHelp = vi.fn(() => Effect.succeed({
      entity_types_by_domain: {}, entity_type_catalog: {},
      connection_type_catalog: { 'archimate-association': { symmetric: true }, 'archimate-serving': { symmetric: false } },
      purpose_line_entity_types: { stakeholders: [], concerns: [] },
    }))
    const directedOf = useRelationDirections({ getWriteHelp })
    expect(directedOf({ connType: 'archimate-association' })).toBe(true)

    await vi.waitFor(() => { expect(directedOf({ connType: 'archimate-association' })).toBe(false) })
    expect(directedOf({ connType: 'archimate-serving' })).toBe(true)
    expect(directedOf({ connType: 'something-undeclared' })).toBe(true)
    expect(getWriteHelp).toHaveBeenCalledTimes(1)
  })
})
