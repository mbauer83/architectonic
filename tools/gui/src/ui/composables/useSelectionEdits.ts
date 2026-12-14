/**
 * The writes a diagram's selection panel makes without leaving the picture: a connection's edge label, and a
 * classifier's or one attribute's metadata. Each reloads the diagram when it succeeds.
 *
 * The selection (`useDiagramSvgSelection`) owns what is selected; this owns what is written about it.
 */
import { Exit } from 'effect'
import { watch, ref, type Ref } from 'vue'
import type { ModelService } from '../../application/ModelService'
import type { DiagramConnection, WriteResult } from '../../domain'
import type { RepoError } from '../../ports/ModelRepository'
import { useMutation } from './useMutation'

export function useSelectionEdits(options: {
  svc: ModelService
  diagramId: Ref<string>
  selectedConnection: Ref<DiagramConnection | null>
  reload: () => void
}) {
  const { svc, diagramId, selectedConnection, reload } = options
  const edgeLabelInput = ref('')
  const edgeLabelMutation = useMutation<WriteResult, RepoError>()
  watch(selectedConnection, (conn) => { edgeLabelInput.value = conn?.edge_label_override ?? '' })
  // Metadata edits from the sidebar (a classifier's descriptive fields, or one attribute's
  // multiplicity/optional/default/role/provenance) go through the id-addressed server-merge patch:
  // only the target ids + delta leave the browser, and a successful write reloads the diagram.
  const metadataMutation = useMutation<WriteResult, RepoError>()
  const patchEntityMetadata = async (payload: {
    classifierId: string
    attributeId?: string
    patch: Record<string, unknown>
  }): Promise<void> => {
    if (!diagramId.value) return
    // Which of two addressed resources is being written is decided *here*, by whether the sidebar
    // handed us an attribute — not by a field in the body. The server forbids that field, and sending
    // it made every attribute edit a 422.
    const body = { patch: payload.patch, dry_run: false }
    const exit = await metadataMutation.run(
      payload.attributeId === undefined
        ? svc.patchDiagramClassifierMetadata(diagramId.value, payload.classifierId, body)
        : svc.patchDiagramAttributeMetadata(
            diagramId.value, payload.classifierId, payload.attributeId, body,
          ),
    )
    if (Exit.isSuccess(exit)) reload()
  }

  let savingEdgeLabel = false
  const saveEdgeLabel = async () => {
    if (savingEdgeLabel) return
    const conn = selectedConnection.value
    if (!conn?.edge_key || !diagramId.value) return
    const rawLabel = edgeLabelInput.value.trim()
    const label = rawLabel.length > 0 ? rawLabel : null
    savingEdgeLabel = true
    try {
      const exit = await edgeLabelMutation.run(
        svc.setEdgeLabel(diagramId.value, conn.edge_key, { label, dry_run: false }),
      )
      if (Exit.isSuccess(exit)) reload()
    } finally {
      savingEdgeLabel = false
    }
  }

  return { edgeLabelInput, edgeLabelMutation, saveEdgeLabel, metadataMutation, patchEntityMetadata }
}
