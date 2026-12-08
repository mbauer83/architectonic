import { computed, reactive, watch, type Ref } from 'vue'
import type { NotFoundError } from '../../domain'
import type { DiagramStructure, RenderingOption } from '../../domain/schemas/diagramStructure'
import type { RepoError } from '../../ports/repositoryErrors'
import type { ModelService } from '../../application/ModelService'
import { useQuery } from './useQuery'

/**
 * The rendering options a diagram's type offers, as its structure declares them, and the diagram's choice of
 * each while it is edited: seeded from what the diagram stores, every option at its default otherwise.
 *
 * Nothing here names an option: the controls are built from the declaration the type serves, so a type that
 * offers a new one is given a control for it without a change here. Sent whole on save; the server stores
 * only the values that are not the option's default.
 */
export function useDiagramRenderingOptions(
  svc: Pick<ModelService, 'getDiagramTypeStructure'>,
  diagramType: Ref<string | null | undefined>,
) {
  const query = useQuery<DiagramStructure, RepoError | NotFoundError>()
  const stored = reactive<Record<string, string>>({})
  const chosen = reactive<Record<string, string>>({})

  watch(diagramType, (type) => {
    if (type) query.run(svc.getDiagramTypeStructure(type))
    else query.reset()
  }, { immediate: true })

  const offered = computed<readonly RenderingOption[]>(() => query.data.value?.rendering_options ?? [])

  const valueOf = (option: RenderingOption): string => {
    const value = chosen[option.name] ?? stored[option.name]
    return value !== undefined && option.values.some((v) => v.value === value) ? value : option.default
  }

  /** The diagram's stored values, as its read states them; an option it does not state is at its default. */
  const seed = (values: Readonly<Record<string, string>> | undefined) => {
    for (const key of Object.keys(stored)) Reflect.deleteProperty(stored, key)
    for (const key of Object.keys(chosen)) Reflect.deleteProperty(chosen, key)
    Object.assign(stored, values ?? {})
  }

  const choose = (name: string, value: string) => { chosen[name] = value }

  /** Every offered option at the value it is drawn with; empty for a type that offers none. */
  const forWrite = (): Record<string, string> =>
    Object.fromEntries(offered.value.map((option) => [option.name, valueOf(option)]))

  /** The values the diagram stored when it was read: what a preview of an edit to it switches from. */
  const storedValues = (): Record<string, string> => ({ ...stored })

  return { offered, valueOf, seed, choose, forWrite, storedValues }
}
