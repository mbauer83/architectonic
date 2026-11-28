/**
 * The path each edge of a graph canvas is drawn along (`graphEdgeRouting`).
 *
 * A straight edge is clipped at its ends on every frame: that is arithmetic. A cluster's elbows are
 * routed, and routing a scene costs a frame or several (about 150 ms for forty nodes and sixty edges),
 * so it is done once the nodes have come to rest — a cluster layout tweens, and a node is dragged —
 * and until then each elbow is drawn the simple way, centre row to centre row. The routes are kept
 * only for the positions they were routed for; any movement retires them until the next rest.
 */
import { computed, onBeforeUnmount, shallowRef, watch, type Ref } from 'vue'
import type { GraphEdge, GraphNode } from './useForceGraph'
import { clippedStraightPath, routedElbowPaths, type NodeFootprint } from '../components/graphEdgeRouting'
import { edgePathFor } from '../components/GraphCanvas.helpers'

/** How long the nodes stay where they are before their elbows are routed. */
const AT_REST_MS = 120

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
  const routed = shallowRef<{ readonly placement: string; readonly paths: ReadonlyMap<number, string> } | null>(null)
  let timer: ReturnType<typeof setTimeout> | undefined
  watch(placement, (now) => {
    clearTimeout(timer)
    if (!now) return
    timer = setTimeout(() => {
      const list = edges.value
      routed.value = {
        placement: now,
        paths: routedElbowPaths(nodes.value, list, footprintOf, (index) => decoratedOf(list[index])),
      }
    }, AT_REST_MS)
  }, { immediate: true })
  onBeforeUnmount(() => clearTimeout(timer))

  const byId = computed(() => new Map(nodes.value.map((node) => [node.id, node])))

  /** The path edge *index* is drawn along now. */
  const pathOf = (edge: GraphEdge, index: number): string => {
    if (elbows.value) {
      const kept = routed.value?.placement === placement.value ? routed.value.paths.get(index) : undefined
      return kept ?? edgePathFor(nodes.value, edge, true, (id) => footprintOf(id).radius)
    }
    const src = byId.value.get(edge.source)
    const tgt = byId.value.get(edge.target)
    return src && tgt ? clippedStraightPath(src, tgt, footprintOf(src.id), footprintOf(tgt.id)) : ''
  }
  return { pathOf }
}
