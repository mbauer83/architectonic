/**
 * One analysis's completeness report, with every check's gaps gathered from the report's pages.
 *
 * The server states each check's verdict and count on the envelope and pages the gaps behind them —
 * `{check, node_id, name}` rows — because the gaps grow with the analysis. A wizard that marks the
 * nodes a check found wanting needs all of them, so this walks the pages and files each gap under
 * its check. The argument pass's rows (`case.<key>`) are not the method's checks and are left out.
 */
import { apiUrl } from '../../adapters/http/apiAddress'
import type { AssuranceAnalysisCompleteness } from '../../domain/schemas/assurance-analyses'
import { walkEveryPage } from '../../adapters/http/pageWalk'

export interface CompletenessGap { readonly check: string, readonly node_id: string, readonly name: string }

interface CheckVerdict { readonly passed: boolean, readonly gap_count: number }

export interface FiledCheck extends CheckVerdict { gaps: { node_id: string, name: string }[] }

export interface AnalysisCompleteness {
  passed: boolean
  checks: Record<string, FiledCheck>
  baseline_count?: number
  incident_count?: number
}

/** Each gap filed under its check; a check with no gaps keeps an empty list. */
export function fileGaps(
  checks: Readonly<Record<string, CheckVerdict>>, gaps: readonly CompletenessGap[],
): Record<string, FiledCheck> {
  const filed: Record<string, FiledCheck> = Object.fromEntries(
    Object.entries(checks).map(([key, verdict]) => [key, { ...verdict, gaps: [] }]),
  )
  for (const gap of gaps) filed[gap.check]?.gaps.push({ node_id: gap.node_id, name: gap.name })
  return filed
}

export async function fetchAnalysisCompleteness(analysisId: string): Promise<AnalysisCompleteness | null> {
  const read = await walkEveryPage<CompletenessGap, AssuranceAnalysisCompleteness>(
    apiUrl(`/api/assurance/analyses/${encodeURIComponent(analysisId)}/completeness`),
  )
  if (!read.ok) return null
  const { passed, checks, baseline_count: baselines, incident_count: incidents } = read.envelope
  return {
    passed,
    checks: fileGaps(checks, read.items),
    ...(baselines == null ? {} : { baseline_count: baselines }),
    ...(incidents == null ? {} : { incident_count: incidents }),
  }
}
