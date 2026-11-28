/**
 * The classifiers the workspace already has, as the data-type canvas needs them while a card is named (DT-6): a name
 * the workspace has is said under the field — "A classifier named Entity exists in this workspace (W333)" — and
 * Enter still names it, since W333 is a warning. Read once when the canvas opens (`StructureCanvas.opens`), from the
 * type's own catalogue, which already scopes what a diagram may see (an enterprise diagram sees only enterprise
 * classifiers); the classifiers this diagram holds are read from the session's content instead, as it stands.
 */
import { shallowRef } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../../application/ModelService'
import type { DatatypeClassifierInfo } from '../../../domain/schemas/diagram-types'
import type { StructureContent } from '../../../domain/structureOffers'
import { classifiersOf, nameOf } from './datatypeContent'

/** The workspace's classifier names outside the diagram last opened, by their lowered form, each with its label. */
const known = shallowRef<ReadonlyMap<string, string>>(new Map())

/** A page of the catalogue is at most this long; the cursor is followed past it. */
const PAGE = 500

/**
 * Read the workspace's classifiers for the canvas of `diagram`, and answer them — this diagram's own among them; on
 * failure nothing is warned of, and none is answered.
 */
export const readWorkspaceClassifiers = async (
  service: Pick<ModelService, 'getDatatypeTypes'>, diagram: string,
): Promise<readonly DatatypeClassifierInfo[]> => {
  const all: DatatypeClassifierInfo[] = []
  let cursor: string | undefined
  try {
    do {
      const page = await Effect.runPromise(service.getDatatypeTypes({ limit: PAGE, cursor, diagramId: diagram }))
      all.push(...page.classifiers)
      cursor = page.next_cursor ?? undefined
    } while (cursor)
  } catch {
    return []
  }
  known.value = new Map(all.filter((one) => one.host_diagram_id !== diagram)
    .map((one) => [one.label.trim().toLowerCase(), one.label]))
  return all
}

/**
 * Why naming `node` `typed` collides (W333): a built-in primitive's name, another card's on this diagram, or a
 * classifier elsewhere in the workspace; null where it does not.
 */
export const nameClash = (
  content: StructureContent, primitives: readonly string[], node: string, typed: string,
): string | null => {
  const name = typed.trim()
  if (!name) return null
  if (primitives.includes(name)) return `${name} is a built-in primitive type (W333)`
  const lowered = name.toLowerCase()
  const here = classifiersOf(content).find((one) => one.id !== node && nameOf(one).trim().toLowerCase() === lowered)
  if (here) return `A classifier named ${nameOf(here)} is already on this diagram (W333)`
  const elsewhere = known.value.get(lowered)
  return elsewhere ? `A classifier named ${elsewhere} exists in this workspace (W333)` : null
}
