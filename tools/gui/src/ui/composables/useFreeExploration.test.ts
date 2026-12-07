import { Effect } from 'effect'
import { ref } from 'vue'
import { describe, expect, it, vi } from 'vitest'
import { NetworkError } from '../../domain/errors'
import { useForceGraph } from './useForceGraph'
import { useFreeExploration } from './useFreeExploration'

/**
 * The drawn edges are the model's edges among the drawn nodes.
 *
 * Free exploration used to ask each node for its own connections and add exactly those, so an
 * edge between two neighbours — incident to neither the root nor any node expanded so far — was
 * never in any response. Nothing filtered it out; it was never asked for. Two people looking at
 * the same set of nodes therefore saw different graphs, decided by the order they clicked in.
 *
 * The fixture is the smallest shape that can tell the two apart: a root whose two neighbours are
 * also connected to each other. A fixture without that edge passes against the defect.
 */

const ROOT = 'REQ@1.a.root'
const LEFT = 'REQ@2.b.left'
const RIGHT = 'REQ@3.c.right'
const OUTSIDE = 'REQ@4.d.outside'

/** Every edge in the little model, as `[source, target]`. */
const MODEL: ReadonlyArray<readonly [string, string]> = [
  [ROOT, LEFT],
  [ROOT, RIGHT],
  [LEFT, RIGHT],
  [RIGHT, OUTSIDE],
]

const connection = ([source, target]: readonly [string, string]) => ({
  artifact_id: `${source}---${target}@@archimate-association`,
  source,
  target,
  conn_type: 'archimate-association',
  version: '0.1.0',
  status: 'active',
  path: '',
  content_text: '',
  associated_entities: [],
  src_multiplicity: '',
  tgt_multiplicity: '',
  specializations: [],
  metadata: {},
  source_name: source,
  target_name: target,
})

/** A whole entity, since that is what the read answers. Exploration uses six of these fields; the
 * rest are here because a partial stand-in would be asserting past the contract rather than
 * meeting it. */
const entity = (id: string) => ({
  artifact_id: id, artifact_type: 'requirement', name: id, version: '0.1.0', status: 'active',
  domain: 'motivation', subdomain: 'requirement', record_type: 'entity' as const, path: '',
  keywords: [], properties: {}, attributes: {}, specializations: [], display_blocks: {}, extra: {},
  referenced_in_documents: [], referenced_in_diagrams: [], referenced_in_scratchpads: [], addressed_by_diagrams: [], attribute_links: [], conn_in: 0, conn_sym: 0, conn_out: 0,
  baseline_standing: { kind: 'enterprise-baseline' as const },
})

/** Enough of `ModelService` for exploration, answering from `MODEL`. */
function fakeService() {
  const fail = { among: false, connections: false }
  const problem = new NetworkError({ status: 503, message: 'Connections unavailable' })
  const asked: string[][] = []
  return {
    asked, fail,
    svc: {
      getEntity: (id: string) => Effect.succeed(entity(id)),
      getConnections: (entityId: string) =>
        fail.connections
          ? Effect.fail(problem)
          : Effect.succeed(MODEL.filter(([s, t]) => s === entityId || t === entityId).map(connection)),
      getConnectionsAmong: (entityIds: readonly string[]) => {
        asked.push([...entityIds])
        if (fail.among) return Effect.fail(problem)
        const inSet = new Set(entityIds)
        return Effect.succeed(MODEL.filter(([s, t]) => inSet.has(s) && inSet.has(t)).map(connection))
      },
    },
  }
}

function explorer(rootId: string) {
  const graph = useForceGraph(() => 1200, () => 800)
  const { svc, asked, fail } = fakeService()
  const root = ref(rootId)
  const relayout = vi.fn()
  const exploration = useFreeExploration({
    svc,
    nodes: graph.nodes,
    edges: graph.edges,
    rootId: root,
    active: ref(true),
    addNode: graph.addNode,
    addEdge: graph.addEdge,
    markExpanded: graph.markExpanded,
    spreadAroundParent: graph.spreadAroundParent,
    relayout,
    isAggregateNodeId: (id: string) => id.startsWith('agg:'),
    selectNode: () => {},
  })
  return { graph, exploration, asked, root, fail, relayout }
}

/** The drawn edges as `source→target` pairs, order-independent. */
const drawn = (graph: ReturnType<typeof useForceGraph>): Set<string> =>
  new Set(graph.edges.value.map((e) => `${e.source}→${e.target}`))

describe('the first hop draws every relation among the nodes it shows', () => {
  it('draws the edge between two neighbours, which no star query names', async () => {
    const { graph, exploration } = explorer(ROOT)

    await exploration.loadRoot()

    expect(drawn(graph)).toEqual(new Set([
      `${ROOT}→${LEFT}`, `${ROOT}→${RIGHT}`, `${LEFT}→${RIGHT}`,
    ]))
  })

  it('leaves out a relation to an entity it is not showing', async () => {
    const { graph, exploration } = explorer(ROOT)

    await exploration.loadRoot()

    expect(graph.nodes.value.map((n) => n.id)).not.toContain(OUTSIDE)
    expect(drawn(graph)).not.toContain(`${RIGHT}→${OUTSIDE}`)
  })

  it('asks about the nodes it is going to draw, not about one node at a time', async () => {
    const { exploration, asked } = explorer(ROOT)

    await exploration.loadRoot()

    expect(asked).toEqual([[ROOT, LEFT, RIGHT]])
  })

  it('never asks about an aggregate, which stands for a group rather than being an entity', async () => {
    const { graph, exploration, asked } = explorer(ROOT)
    graph.addNode({ id: 'agg:motivation', label: 'Motivation', type: 'AGG' })

    await exploration.loadRoot()

    expect(asked.flat()).not.toContain('agg:motivation')
  })
})

describe('the same nodes give the same graph however they were reached', () => {
  it('expanding a neighbour adds what that neighbour reaches, and no more', async () => {
    const { graph, exploration } = explorer(ROOT)
    await exploration.loadRoot()

    await exploration.expandNode(RIGHT)

    expect(drawn(graph)).toEqual(new Set([
      `${ROOT}→${LEFT}`, `${ROOT}→${RIGHT}`, `${LEFT}→${RIGHT}`, `${RIGHT}→${OUTSIDE}`,
    ]))
  })

  it('reaching the same population by a different route draws the same edges', async () => {
    const viaRight = explorer(ROOT)
    await viaRight.exploration.loadRoot()
    await viaRight.exploration.expandNode(RIGHT)

    const viaOutside = explorer(OUTSIDE)
    await viaOutside.exploration.loadRoot()
    await viaOutside.exploration.expandNode(RIGHT)

    expect(drawn(viaOutside.graph)).toEqual(drawn(viaRight.graph))
  })
})

describe('failed neighbourhood reads', () => {
  it.each(['among', 'connections'] as const)('reports an expansion failure from %s without publishing the hop', async (step) => {
    const { graph, exploration, fail, relayout } = explorer(ROOT)
    await exploration.loadRoot()
    const before = graph.nodes.value.map((node) => ({ ...node }))
    const beforeEdges = drawn(graph)
    relayout.mockClear()
    fail[step] = true

    await exploration.expandNode(RIGHT)

    expect(exploration.errorMessage.value).toContain('Connections unavailable')
    expect(graph.nodes.value).toEqual(before)
    expect(drawn(graph)).toEqual(beforeEdges)
    expect(relayout).not.toHaveBeenCalled()

    fail[step] = false
    await exploration.expandNode(RIGHT)
    expect(exploration.errorMessage.value).toBeNull()
    expect(graph.nodes.value.some((node) => node.id === OUTSIDE)).toBe(true)
  })

  it('keeps the previous graph when the next root cannot load its complete edge set', async () => {
    const { graph, exploration, root, fail } = explorer(ROOT)
    await exploration.loadRoot()
    const before = graph.nodes.value.map((node) => ({ ...node }))
    const beforeEdges = drawn(graph)
    root.value = OUTSIDE
    fail.among = true

    await exploration.loadRoot()

    expect(exploration.errorMessage.value).toContain('Connections unavailable')
    expect(graph.nodes.value).toEqual(before)
    expect(drawn(graph)).toEqual(beforeEdges)
  })
})
