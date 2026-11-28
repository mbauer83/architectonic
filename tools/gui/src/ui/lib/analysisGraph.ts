/**
 * One analysis's nodes and the edges among them, as the method wizards read them.
 *
 * The STPA, CAST and GRC wizards each spelled this read: the analysis's nodes, every visible edge,
 * and the edges kept whose both ends are among those nodes. Both lists are pages now, so the walk
 * is `walkEveryPage`'s, and the three wizards share this one reading of it.
 */
import { apiUrl } from '../../adapters/http/apiAddress'
import { walkEveryPage } from '../../adapters/http/pageWalk'

const LOCKED = 423

interface NodeIdentity { readonly node_id: string }
interface EdgeEnds { readonly source_id: string, readonly target_id: string }

export type AnalysisGraph<N, E> =
  | { readonly state: 'read', readonly nodes: N[], readonly edges: E[] }
  | { readonly state: 'locked' }
  | { readonly state: 'failed', readonly status: number }

export async function fetchAnalysisGraph<N extends NodeIdentity, E extends EdgeEnds>(
  analysisId: string,
): Promise<AnalysisGraph<N, E>> {
  const [nodes, edges] = await Promise.all([
    walkEveryPage<N>(apiUrl(`/api/assurance/nodes?analysis_id=${encodeURIComponent(analysisId)}`)),
    walkEveryPage<E>(apiUrl('/api/assurance/edges')),
  ])
  if (!nodes.ok) return nodes.status === LOCKED ? { state: 'locked' } : { state: 'failed', status: nodes.status }
  if (!edges.ok) return edges.status === LOCKED ? { state: 'locked' } : { state: 'failed', status: edges.status }
  const ids = new Set(nodes.items.map((n) => n.node_id))
  return {
    state: 'read',
    nodes: nodes.items,
    edges: edges.items.filter((e) => ids.has(e.source_id) && ids.has(e.target_id)),
  }
}
