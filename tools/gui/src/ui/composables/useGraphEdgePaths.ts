/**
 * The path each edge of a graph canvas is drawn along: a cluster's elbows centre row to centre row
 * (`edgePathFor`), and a straight edge stopped where it leaves each end's footprint (`graphEdgeEnds`).
 */
import { computed, type Ref } from 'vue'
import type { GraphEdge, GraphNode } from './useForceGraph'
import { clippedStraightPath, type NodeFootprint } from '../components/graphEdgeEnds'
import { edgePathFor } from '../components/GraphCanvas.helpers'

interface Sources {
  readonly nodes: Ref<readonly GraphNode[]>
  /** Whether the edges are a cluster's elbows rather than straight lines. */
  readonly elbows: Ref<boolean>
  readonly footprintOf: (id: string) => NodeFootprint
}

export function useGraphEdgePaths({ nodes, elbows, footprintOf }: Sources) {
  const byId = computed(() => new Map(nodes.value.map((node) => [node.id, node])))

  /** The path *edge* is drawn along now. */
  const pathOf = (edge: GraphEdge): string => {
    if (elbows.value) return edgePathFor(nodes.value, edge, true, (id) => footprintOf(id).radius)
    const src = byId.value.get(edge.source)
    const tgt = byId.value.get(edge.target)
    return src && tgt ? clippedStraightPath(src, tgt, footprintOf(src.id), footprintOf(tgt.id)) : ''
  }

  return { pathOf }
}
