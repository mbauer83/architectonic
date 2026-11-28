/**
 * The path each edge of a graph canvas is drawn along (`graphEdgeRouting`).
 *
 * A straight edge is clipped at its ends on every frame: that is arithmetic. A cluster's elbows are
 * routed once the nodes are at rest (`useRoutesAtRest`) — a cluster layout tweens, and a node is
 * dragged — and until then each elbow is drawn the simple way, centre row to centre row.
 */
import { computed, type Ref } from 'vue'
import type { GraphEdge, GraphNode } from './useForceGraph'
import { useRoutesAtRest } from './useRoutesAtRest'
import { clippedStraightPath, routedElbowPaths, type NodeFootprint } from '../components/graphEdgeRouting'
import { edgePathFor } from '../components/GraphCanvas.helpers'

interface Sources {
  readonly nodes: Ref<readonly GraphNode[]>
  readonly edges: Ref<readonly GraphEdge[]>
  /** Whether the edges are a cluster's elbows rather than straight lines. */
  readonly elbows: Ref<boolean>
  readonly footprintOf: (id: string) => NodeFootprint
  /** Whether an edge carries a decoration at its source and its target end. */
  readonly decoratedOf: (edge: GraphEdge) => readonly [boolean, boolean]
}

export function useGraphEdgePaths({ nodes, edges, elbows, footprintOf, decoratedOf }: Sources) {
  const placement = computed(() => (elbows.value
    ? `${nodes.value.map((node) => `${node.id}:${Math.round(node.x)}:${Math.round(node.y)}`).join('|')}`
      + `#${edges.value.map((edge) => `${edge.source}>${edge.target}`).join('|')}`
    : ''))
  const routed = useRoutesAtRest(placement, () => {
    const list = edges.value
    return routedElbowPaths(nodes.value, list, footprintOf, (index) => decoratedOf(list[index]))
  })

  const byId = computed(() => new Map(nodes.value.map((node) => [node.id, node])))

  /** The path edge *index* is drawn along now. */
  const pathOf = (edge: GraphEdge, index: number): string => {
    if (elbows.value) {
      return routed()?.get(index) ?? edgePathFor(nodes.value, edge, true, (id) => footprintOf(id).radius)
    }
    const src = byId.value.get(edge.source)
    const tgt = byId.value.get(edge.target)
    return src && tgt ? clippedStraightPath(src, tgt, footprintOf(src.id), footprintOf(tgt.id)) : ''
  }
  return { pathOf }
}
