import { AssuranceNodeListSchema } from '../../domain/schemas/assurance'
import {
  AssuranceAnalysisRecordSchema, EngagementAssignmentSchema,
  type AssuranceAnalysisRecord, type EngagementAssignment,
} from '../../domain/schemas/assurance-analyses'
import { decoded, everyItem, request } from './accessClient'
import { buildUrl } from './httpTransport'

/**
 * The assurance items that record no engagement, over HTTP: those made before items recorded one, and
 * the act that gives them all to one engagement. The listings are the store's own, narrowed by
 * `unassigned`; giving them is a system administrator's (`POST /api/assurance/assign-engagement`).
 * A refusal — the store locked, the reader not cleared — is thrown as `AccessRefused`.
 */

/** Every analysis the reader may see that records no engagement. */
export const listUnassignedAnalyses = (): Promise<readonly AssuranceAnalysisRecord[]> =>
  everyItem(buildUrl('/assurance/analyses', { unassigned: true }), AssuranceAnalysisRecordSchema)

/** How many nodes the reader may see record no engagement, and whether the reader sees only part of the store. */
export const countUnassignedNodes = async (): Promise<{ readonly total: number, readonly limited: boolean }> => {
  const page = await decoded(
    await request(buildUrl('/assurance/nodes', { unassigned: true, limit: 1 }), 'GET'), AssuranceNodeListSchema,
  )
  return { total: page.total, limited: page.visibility_limited }
}

const assignment = async (engagement: string, dryRun: boolean): Promise<EngagementAssignment> => decoded(
  await request(buildUrl('/assurance/assign-engagement'), 'POST', { engagement, dry_run: dryRun }),
  EngagementAssignmentSchema,
)

/**
 * Give `engagement` to the analyses, nodes, security snapshots and VEX assessments with no engagement that the
 * caller may read, and to the edges with none between two of its items; those above the caller's view are left
 * as they are and only counted.
 */
export const assignUnassigned = (engagement: string): Promise<EngagementAssignment> => assignment(engagement, false)

/** What `assignUnassigned` would give `engagement`, counted, with nothing written. */
export const previewAssignment = (engagement: string): Promise<EngagementAssignment> => assignment(engagement, true)
