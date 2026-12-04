/**
 * Pure helpers for AssuranceArchRefList: how one reference is addressed for removal, what a
 * re-targeting asks for, and what its answer says. The wire shapes are the generated contract's,
 * so a route that changes its answer fails the typecheck here.
 */
import { apiUrl } from '../../adapters/http/apiAddress'
import type { components } from '../../domain/schemas/openapi.generated'

type Retargeted = components['schemas']['AssuranceArchRefsRetargetedResponse']

export interface ArchRef {
  arch_artifact_id: string
  ref_type: string
}

/** Two references of one node differ by element or by kind, so both make the key. */
export function referenceKey(ref: ArchRef): string {
  return `${ref.ref_type} ${ref.arch_artifact_id}`
}

/** Where this page removes a reference: the collection, with the three values it was registered with. */
export function removalUrl(nodeId: string, ref: ArchRef): string {
  const query = new URLSearchParams({
    assurance_node_id: nodeId,
    arch_artifact_id: ref.arch_artifact_id,
    ref_type: ref.ref_type,
  })
  return apiUrl(`/api/assurance/arch-refs?${query.toString()}`)
}

export function retargetBody(fromId: string, toId: string, dryRun: boolean): Record<string, unknown> {
  return { from_arch_artifact_id: fromId, to_arch_artifact_id: toId.trim(), dry_run: dryRun }
}

export interface RetargetOutcome {
  toId: string
  moved: number
  alreadyHeld: number
  visibilityLimited: boolean
  applied: boolean
}

export function parseRetargeted(raw: Retargeted): RetargetOutcome {
  const alreadyHeld = raw.moved.filter((move) => move.outcome === 'already-held').length
  return {
    toId: raw.to_arch_artifact_id,
    moved: raw.moved_count - alreadyHeld,
    alreadyHeld,
    visibilityLimited: raw.visibility_limited,
    applied: !raw.dry_run,
  }
}

const references = (count: number): string => `${count} reference${count === 1 ? '' : 's'}`

/** One sentence for the preview and for the result: what moves, and what was already there. */
export function retargetSummary(outcome: RetargetOutcome): string {
  const total = outcome.moved + outcome.alreadyHeld
  if (total === 0) return 'No reference you can change names this element.'
  const verb = outcome.applied ? 'moved' : 'would move'
  const held = outcome.alreadyHeld > 0
    ? ` ${outcome.alreadyHeld} of them ${outcome.applied ? 'was' : 'is'} already held there and ` +
      `${outcome.applied ? 'was' : 'would be'} removed here.`
    : ''
  return `${references(total)} ${verb} to ${outcome.toId}.${held}`
}

/** What a refusal says, from the shared error envelope; the status when it says nothing. */
export function refusalMessage(status: number, body: unknown): string {
  const detail = typeof body === 'object' && body !== null ? (body as { detail?: unknown }).detail : undefined
  const message = typeof detail === 'object' && detail !== null ? (detail as { message?: unknown }).message : undefined
  if (typeof message === 'string' && message) return message
  if (status === 423) return 'Store locked'
  if (status === 404) return 'Reference not found'
  return `HTTP ${status}`
}
