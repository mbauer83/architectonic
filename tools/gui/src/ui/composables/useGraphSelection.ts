/**
 * What the reader has selected in an explored graph: one node, one edge, or nothing.
 *
 * A node and an edge are never selected together, so the three moves live in one place and
 * each one leaves the pair consistent. The selected node's detail is fetched here because
 * selecting is the only thing that asks for it.
 */
import { computed, ref, type Ref } from 'vue'
import { useQuery } from './useQuery'
import type { GraphEdge } from './useForceGraph'
import type { ModelService } from '../../application/ModelService'
import type { EntityDetail, NotFoundError } from '../../domain'
import type { MarkdownError } from '../../application/MarkdownService'
import type { RepoError } from '../../ports/ModelRepository'

export const useGraphSelection = (svc: ModelService) => {
  const selectedId = ref<string | null>(null)
  const selectedEdge: Ref<GraphEdge | null> = ref(null)
  const selectedDetail = useQuery<EntityDetail, RepoError | NotFoundError | MarkdownError>()

  const selectNode = (id: string) => {
    selectedId.value = id
    selectedEdge.value = null
    selectedDetail.run(svc.getEntity(id))
  }

  const selectEdge = (edge: GraphEdge) => {
    selectedEdge.value = edge
    selectedId.value = null
  }

  /** Clicking away from everything deselects, which is what puts the fullscreen sidebar away. */
  const clearGraphSelection = () => {
    selectedId.value = null
    selectedEdge.value = null
  }

  return {
    selectedId, selectedEdge, selectedDetail,
    detail: computed(() => selectedDetail.data.value),
    selectNode, selectEdge, clearGraphSelection,
  }
}
