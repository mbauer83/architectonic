import type { AttributeLink } from '../../domain/schemas/entities'
import { diagramDetailRoute, documentDetailRoute, entityDetailRoute } from '../router/artifactRoutes'

/**
 * Where following an attribute's address takes the reader, in the three states the server resolved.
 *
 * Its own module so the decision is tested apart from the markup, and so the route for an internal
 * address is spelt by the same builders as every other detail link.
 */
export type AttributeLinkTarget =
  | { readonly state: 'internal'; readonly to: string }
  | { readonly state: 'external'; readonly href: string }
  | { readonly state: 'unresolvable'; readonly reason: string }

const ROUTE_BY_KIND = {
  entity: entityDetailRoute,
  document: documentDetailRoute,
  diagram: diagramDetailRoute,
} as const

const UNKNOWN_REASON = 'it leads nowhere a reader can be sent'

export const attributeLinkTarget = (link: AttributeLink): AttributeLinkTarget => {
  if (link.state === 'internal' && link.artifact_id !== undefined && link.kind !== undefined) {
    return { state: 'internal', to: ROUTE_BY_KIND[link.kind](link.artifact_id) }
  }
  if (link.state === 'external' && link.href !== undefined) {
    return { state: 'external', href: link.href }
  }
  return { state: 'unresolvable', reason: link.reason ?? UNKNOWN_REASON }
}
