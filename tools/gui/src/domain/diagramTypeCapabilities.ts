/**
 * What a diagram type may do, as the diagram-type catalogue serves it (`/api/diagram-types`): whether a
 * candidate may be drawn on a diagram of the type, whether the type draws an element again, whether it is
 * arranged on the canvas, and whether it may leave as a portable file. The one
 * reading of those answers in this app, so no view decides a capability by the spelling of a type's name.
 */
import type { DiagramTypeSummary, ReadingOffer } from './schemas/diagram-types'

/** A capability the catalogue states of each diagram type. */
export type DiagramTypeCapability =
  'hosts_candidates' | 'draws_occurrences' | 'restyles_by_attribute' | 'arranges_on_canvas' | 'edits_content_on_canvas'
  | 'leaves_as_portable_file'

/** Whether *diagramType* has *capability* as *types* state it; false for a type they do not list. */
export const typeCan = (
  types: readonly DiagramTypeSummary[], diagramType: string | null | undefined, capability: DiagramTypeCapability,
): boolean => types.some((one) => one.key === diagramType && one[capability])

/**
 * What reading a diagram of *diagramType* offers as *types* state it. `null`: the type offers none.
 * `undefined`: the catalogue has not answered for the type, so nothing is known and nothing is offered yet.
 */
export const readingOfferedBy = (
  types: readonly DiagramTypeSummary[], diagramType: string | null | undefined,
): ReadingOffer | null | undefined => types.find((one) => one.key === diagramType)?.reading
