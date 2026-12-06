import { Effect } from 'effect'
import { ref, type Ref } from 'vue'
import type { ConnectionList } from '../../domain'
import type { ModelService } from '../../application/ModelService'
import { failureOf, formatEffectError } from '../lib/errors'
import type { GraphNode } from './useForceGraph'
import { friendlyEntityName } from '../views/GraphExploreView.helpers'

/**
 * Incremental exploration outward from a root entity: load its neighbourhood, expand a node
 * on demand, and keep node metadata filled in as new nodes arrive.
 *
 * The counterpart to viewpoint-driven execution, which renders a fixed population computed
 * server-side. Here the population grows one hop at a time in response to the user, so the
 * two differ in what triggers a layout and in what "the current result" even means. They
 * live apart for that reason rather than as branches inside one loader.
 *
 * What they do **not** differ about is which relations exist between the elements on screen.
 * The loaded edges are the model's edges among the loaded nodes — the same invariant the
 * viewpoint path states — so two people looking at the same nodes hold the same graph however
 * they got there. Legibility is a filter over a complete set, never a fetch strategy: by default
 * the view draws only the relations of what was explored, and those between neighbours on request
 * (`lib/focusRelations`).
 */
//: How many times to sweep for nodes still missing a domain. Two would cover one concurrent
//: expansion; three leaves room for a second without ever looping unboundedly.
const DOMAIN_RESOLUTION_PASSES = 3

/** The three reads exploration makes, and no more — the shape `useWitnessChain` already uses for
 * the same reason: a dependency typed as the whole service cannot be stood in for without
 * asserting past 100 methods it never calls. */
export type FreeExplorationReads = Pick<
  ModelService, 'getEntity' | 'getConnections' | 'getConnectionsAmong'
>

export interface FreeExplorationDeps {
  svc: FreeExplorationReads
  nodes: Ref<GraphNode[]>
  edges: Ref<unknown[]>
  rootId: Ref<string>
  active: Readonly<Ref<boolean>>
  addNode: (node: {
    id: string; label: string; type: string; addedBy?: string
    specializations?: readonly string[]
  }) => void
  addEdge: (edge: {
    source: string; target: string; connType: string; description?: string
    srcMultiplicity?: string; tgtMultiplicity?: string; specializations?: readonly string[]
  }) => void
  markExpanded: (id: string) => void
  spreadAroundParent: (id: string) => void
  /**
   * Re-apply whichever layout the user currently has selected, centred on `centerId`.
   *
   * Supplied by the view rather than decided here. Which arrangement a mode means is one rule,
   * and the toolbar needs to answer it too; keeping the answer in one place is what stops the
   * two drifting as modes are added — radial was added to this surface long after force and
   * cluster, and had to work on both paths without being written down twice.
   */
  relayout: (centerId?: string) => void
  isAggregateNodeId: (id: string) => boolean
  selectNode: (id: string) => void
}

export function useFreeExploration(deps: FreeExplorationDeps) {
  const {
    svc, nodes, edges, rootId, active, addNode, addEdge, markExpanded, spreadAroundParent,
    relayout, isAggregateNodeId, selectNode,
  } = deps

  const errorMessage = ref<string | null>(null)
  let rootGeneration = 0

  /** What the model knows about an entity that the graph renders: colour, glyph, label, degree. */
  interface EntityFacts {
    domain: string
    artifactType: string
    label: string
    totalConns: number
    specializations: readonly string[]
  }

  /**
   * Look up one entity's renderable facts.
   *
   * An aggregate stands for a group of entities rather than being one, so there is nothing
   * to look up: its id is synthetic and the entity read answers 404. The rejection is swallowed,
   * which would make the wasted request per cluster visible only as console noise.
   */
  const fetchEntityFacts = async (id: string): Promise<EntityFacts | null> => {
    if (isAggregateNodeId(id)) return null
    return Effect.runPromise(svc.getEntity(id))
      .then((d) => ({
        domain: d.domain,
        artifactType: d.artifact_type,
        label: d.name || friendlyEntityName(id),
        totalConns: (d.conn_in ?? 0) + (d.conn_sym ?? 0) + (d.conn_out ?? 0),
        specializations: d.specializations ?? [],
      }))
      .catch(() => null)
  }

  const applyFacts = (n: GraphNode, facts: EntityFacts): void => {
    n.domain = facts.domain
    n.artifactType = facts.artifactType
    n.label = facts.label
    n.totalConns = facts.totalConns
    n.specializations = facts.specializations
  }

  /**
   * Fill in a node's facts in place, for a node already on the canvas.
   *
   * The straggler path only: a node added by an expansion that overlapped this one missed the
   * prefetch below, and would otherwise stay grey until something else moved it.
   */
  const resolveNodeDomain = async (n: GraphNode): Promise<void> => {
    const facts = await fetchEntityFacts(n.id)
    if (facts) applyFacts(n, facts)
  }

  /**
   * Every model connection among the nodes the graph is about to hold.
   *
   * Asked for as one question over the whole population rather than assembled from each node's
   * own connections. A connection between two neighbours is incident to neither the focus nor
   * any node expanded so far, so no star query ever names it: it was not filtered out, it was
   * never asked for, and the drawn edge set therefore depended on click order rather than on the
   * model. Aggregates stand for groups rather than being entities, so they are left out of the
   * question — asking about a synthetic id would only widen it with nothing.
   */
  const edgesAmong = async (nodeIds: Iterable<string>): Promise<ConnectionList> => {
    const entityIds = [...new Set(nodeIds)].filter((id) => !isAggregateNodeId(id))
    return Effect.runPromise(svc.getConnectionsAmong(entityIds))
  }

  const applyNeighbourhood = async (
    entityId: string, conns: ConnectionList, request: { replace: boolean; current: () => boolean },
  ): Promise<void> => {
    const previous = request.replace ? [] : nodes.value
    const beforeIds = new Set(previous.map((node) => node.id))
    const arrivals = new Map<string, string | undefined>()
    for (const c of conns) {
      const otherId = c.source === entityId ? c.target : c.source
      if (!arrivals.has(otherId)) {
        arrivals.set(otherId, beforeIds.has(otherId) ? undefined : entityId)
      }
    }

    // The focus joins the round unless the canvas already knows it — on the root load the graph
    // holds nothing at all, and on a straggler path it holds a node with no domain yet. Left out,
    // it painted grey and id-labelled while every neighbour arrived coloured, and resolved a fetch
    // later, at which point the domain it added to the legend re-framed the whole graph.
    const focusOnCanvas = previous.find((n) => n.id === entityId)
    const unresolved = focusOnCanvas?.domain ? [...arrivals.keys()] : [entityId, ...arrivals.keys()]

    // One parallel round for the whole hop, before anything is shown. This costs no extra
    // waiting: the layout could never run until these landed anyway — and the complete edge set
    // is asked for in the same round, so it arrives with them rather than after a second wait.
    const factsById = new Map<string, EntityFacts>()
    const [complete] = await Promise.all([
      edgesAmong([...beforeIds, entityId, ...arrivals.keys()]),
      ...unresolved.map(async (id) => {
        const facts = await fetchEntityFacts(id)
        if (facts) factsById.set(id, facts)
      }),
    ])

    if (!request.current()) return
    // Commit the whole hop in one paint, including replacement on arrival at a different root.
    if (request.replace) {
      nodes.value = []
      edges.value = []
    }
    if (!focusOnCanvas) {
      addNode({ id: entityId, label: friendlyEntityName(entityId), type: entityId.split('@')[0] })
    }
    for (const [id, addedBy] of arrivals) {
      addNode({ id, label: friendlyEntityName(id), type: id.split('@')[0], addedBy })
    }
    for (const [id, facts] of factsById) {
      const node = nodes.value.find((n) => n.id === id)
      if (node) applyFacts(node, facts)
    }
    for (const c of complete) {
      addEdge({
        source: c.source, target: c.target, connType: c.conn_type, description: c.content_text,
        srcMultiplicity: c.src_multiplicity || undefined,
        tgtMultiplicity: c.tgt_multiplicity || undefined,
        specializations: c.specializations ?? [],
      })
    }
    markExpanded(entityId)
    spreadAroundParent(entityId)

    // Expansion is the one moment the graph should move, and it has to be *seen* to move: a
    // rearrangement that happens between two paints reads as the graph vanishing and coming
    // back already expanded, with no way to tell which nodes are new or where the ones being
    // watched went.
    relayout(entityId)

    // Stragglers: expanding a second node while this one was still loading adds nodes *after*
    // the prefetch above, so they arrive unresolved and the layout that just ran did not know
    // their domain. Bounded rather than "until none remain": resolution can legitimately fail
    // (an aggregate has no record to fetch), and a loop keyed on success would never end.
    for (let pass = 0; pass < DOMAIN_RESOLUTION_PASSES; pass++) {
      const pending = nodes.value.filter((n) => !n.domain && !isAggregateNodeId(n.id))
      if (pending.length === 0) return
      await Promise.all(pending.map(resolveNodeDomain))
      if (!request.current()) return
      relayout(entityId)
    }
  }

  const loadNeighbourhood = async (entityId: string, replace: boolean): Promise<void> => {
    const root = rootId.value
    const generation = rootGeneration
    const current = () => active.value && rootId.value === root && rootGeneration === generation
    if (!current()) return
    errorMessage.value = null
    try {
      const connections = await Effect.runPromise(svc.getConnections(entityId, 'any'))
      if (current()) await applyNeighbourhood(entityId, connections, { replace, current })
    } catch (reason) {
      if (current()) {
        const detail = formatEffectError(failureOf(reason))
        errorMessage.value = `The neighbourhood could not be loaded: ${detail}`
      }
    }
  }

  const expandNode = (entityId: string): Promise<void> => loadNeighbourhood(entityId, false)

  const loadRoot = async (): Promise<void> => {
    rootGeneration++
    if (!rootId.value) return
    const id = rootId.value
    selectNode(id)
    await loadNeighbourhood(id, true)
  }

  return { resolveNodeDomain, expandNode, loadRoot, errorMessage }
}
