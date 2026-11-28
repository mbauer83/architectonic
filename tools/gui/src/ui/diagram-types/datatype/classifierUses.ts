/**
 * Where other diagrams type fields by this diagram's classifiers (DT-24, E334): a classifier another diagram types by
 * cannot be deleted here, and the canvas says so before Save — "ArtifactId cannot be deleted: 2 other diagrams type
 * fields by it", each diagram a link, and the alternative (CC-B12). Read once when the canvas opens, from the type's
 * usages of each classifier this diagram holds; the server refuses the same deletion at Save (E334) whatever this
 * read missed.
 */
import { shallowRef } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../../application/ModelService'
import type { BlockedStep, BlockingPlace } from '../../../domain/canvasMenu'
import type { DatatypeClassifierInfo } from '../../../domain/schemas/diagram-types'
import type { StructureNode } from '../../../domain/structureOffers'
import { nameOf } from './datatypeContent'

/** For each classifier of the diagram last opened, the places elsewhere that type a field by it. */
const uses = shallowRef<ReadonlyMap<string, readonly BlockingPlace[]>>(new Map())

const nameOfDiagram = async (service: Pick<ModelService, 'getDiagram'>, id: string): Promise<string> =>
  Effect.runPromise(service.getDiagram(id)).then((detail) => detail.name, () => id)

/** Read where other diagrams type fields by the classifiers `diagram` holds, as `catalogue` lists them. */
export const readClassifierUses = async (
  service: Pick<ModelService, 'getDatatypeTypeUsages' | 'getDiagram'>, diagram: string,
  catalogue: readonly DatatypeClassifierInfo[],
): Promise<void> => {
  const labels = new Map(catalogue.map((one) => [one.type_id, one.label]))
  const own = catalogue.filter((one) => one.host_diagram_id === diagram)
  const found = await Promise.all(own.map(async (one) => {
    const read = await Effect.runPromise(service.getDatatypeTypeUsages(one.type_id)).catch(() => null)
    return [one.type_id, (read?.items ?? []).filter((use) => use.diagram_id !== diagram)] as const
  }))
  const diagrams = [...new Set(found.flatMap(([, elsewhere]) => elsewhere.map((use) => use.diagram_id)))]
  const names = new Map(await Promise.all(diagrams.map(async (id) => [id, await nameOfDiagram(service, id)] as const)))
  uses.value = new Map(found.filter(([, elsewhere]) => elsewhere.length > 0).map(([id, elsewhere]) => [id,
    elsewhere.map((use) => ({ diagram: { id: use.diagram_id, name: names.get(use.diagram_id) ?? use.diagram_id },
      detail: `${labels.get(use.classifier_local_id) ?? use.classifier_local_id}.${use.attr_name}` }))]))
}

/** Why `card` cannot be deleted here, naming the places that type by it; null where none does. */
export const deletionBlocked = (card: StructureNode): BlockedStep | null => {
  const places = uses.value.get(card.id) ?? []
  const diagrams = new Set(places.map((place) => place.diagram.id)).size
  return places.length ? {
    title: `${nameOf(card)} cannot be deleted`,
    reason: `${diagrams} other diagram${diagrams === 1 ? ' types' : 's type'} fields by it (E334).`,
    places,
    alternative: 'Retype those first; each name opens the diagram.',
  } : null
}
