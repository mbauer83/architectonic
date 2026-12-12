import { computed, watch, type Ref } from 'vue'
import type { DiagramTypeUiConfig, NotFoundError } from '../../domain'
import type { RepoError } from '../../ports/repositoryErrors'
import type { ModelService } from '../../application/ModelService'
import { useQuery } from './useQuery'

/**
 * The UI config of the diagram type a view is showing, fetched whenever the type changes: null until
 * it arrives, and where the type has none. A config for a type the view has since left is discarded.
 */
export function useDiagramTypeUiConfig(
  svc: Pick<ModelService, 'getDiagramTypeUiConfig'>,
  diagramType: Ref<string | null | undefined>,
): Ref<DiagramTypeUiConfig | null> {
  const query = useQuery<DiagramTypeUiConfig, RepoError | NotFoundError>()
  watch(diagramType, (type) => {
    if (type) query.run(svc.getDiagramTypeUiConfig(type))
    else query.reset()
  }, { immediate: true })
  return computed(() => query.data.value)
}

/** The editable-metadata spec for each diagram-only entity type the config declares.
 *
 * Keyed by entity type so a detail panel resolves its own without the generic view knowing any type
 * names — the config is the only place those names live. */
export const editableMetadataByEntityType = <Spec>(
  config: { diagram_only_types?: readonly { entity_type: string; editable_metadata?: Spec }[] } | null,
): Record<string, Spec> => {
  const out: Record<string, Spec> = {}
  for (const own of config?.diagram_only_types ?? []) {
    if (own.editable_metadata) out[own.entity_type] = own.editable_metadata
  }
  return out
}
