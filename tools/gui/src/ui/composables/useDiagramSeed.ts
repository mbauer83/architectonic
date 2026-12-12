/**
 * What a new diagram starts with, where its form was opened on a selection: each selected entity the model holds
 * and the diagram type draws is taken; the others are named, so nothing selected goes missing unsaid.
 *
 * Whether a type draws a kind is the entity search's answer for that type — the picker's own question — asked once
 * per kind. A draft the model does not hold yet has no entry to read, and is left.
 */
import { ref, watch, type Ref } from 'vue'
import { Effect } from 'effect'
import type { EntityDisplayInfo } from '../../domain'
import type { ModelService } from '../../application/ModelService'

export function useDiagramSeed(
  svc: ModelService, seed: () => readonly string[], diagramType: Ref<string>, takesEntities: Ref<boolean>,
  taken: Ref<ReadonlySet<string>>, take: (entity: EntityDisplayInfo) => Promise<void>,
) {
  /** The names of what was selected and is not taken by the type as it stands. */
  const left = ref<readonly string[]>([])
  let read: Promise<readonly (EntityDisplayInfo | string)[]> | null = null
  const selected = () => (read ??= Promise.all(seed().map((id) =>
    Effect.runPromise(svc.getEntityDisplayItem(id)).catch(() => id))))

  const draws = async (type: string, kind: string): Promise<boolean> => {
    const found = await Effect.runPromise(
      svc.searchEntityDisplay({ query: '', limit: 1, diagramType: type, entityTypes: [kind] }),
    ).catch(() => null)
    return (found?.items.length ?? 0) > 0
  }

  const apply = async () => {
    if (!seed().length) return
    const type = diagramType.value
    const entities = await selected()
    const kinds = new Map<string, boolean>()
    const unheld: string[] = []
    for (const entity of entities) {
      if (typeof entity === 'string') { unheld.push(entity); continue }
      if (!takesEntities.value) { unheld.push(entity.name); continue }
      if (!kinds.has(entity.artifact_type)) kinds.set(entity.artifact_type, await draws(type, entity.artifact_type))
      if (diagramType.value !== type) return
      if (!kinds.get(entity.artifact_type)) unheld.push(entity.name)
      else if (!taken.value.has(entity.artifact_id)) await take(entity)
    }
    if (diagramType.value === type) left.value = unheld
  }
  watch([diagramType, takesEntities], () => { void apply() }, { immediate: true })
  return { left }
}
