import { Either, Schema } from 'effect'
import { apiUrl } from '../../adapters/http/apiAddress'
import { AssuranceEdgeListSchema, type AssuranceEnrichedEdge } from '../../domain/schemas/assurance'

/**
 * Every assurance edge with both ends among *nodeIds*: what a picture of those nodes draws.
 *
 * A node's neighbourhood names the edges of the nodes the traversal stood on, so an edge between two
 * of its neighbours is in no neighbourhood until one of them is expanded. This asks the edge listing
 * for the set as one question (`?among=`), the way the architecture explorer asks for the connections
 * among its entities, and walks every page.
 *
 * Quiet on failure: the neighbourhood is already drawn and stays true without these, so a refusal — a
 * store locked meanwhile, a request the server would not take — leaves the picture as the traversal
 * gave it rather than taking it away.
 */
export const fetchAssuranceEdgesAmong = async (
  nodeIds: readonly string[], request: typeof fetch = fetch,
): Promise<readonly AssuranceEnrichedEdge[]> => {
  if (nodeIds.length < 2) return []
  const found: AssuranceEnrichedEdge[] = []
  let cursor: string | null = null
  do {
    const query = new URLSearchParams({ among: nodeIds.join(','), ...(cursor ? { cursor } : {}) })
    const page = await request(apiUrl(`/api/assurance/edges?${query.toString()}`))
      .then(async (response) => (response.ok ? await response.json() as unknown : null))
      .catch(() => null)
    const decoded = Schema.decodeUnknownEither(AssuranceEdgeListSchema)(page)
    if (Either.isLeft(decoded)) return found
    found.push(...decoded.right.items)
    cursor = decoded.right.next_cursor
  } while (cursor !== null)
  return found
}

/**
 * Add to a graph every edge among the nodes it draws.
 *
 * Without this an edge between two neighbours is absent until one of them is expanded, so what a
 * surface could draw would depend on what had been double-clicked. *drawnIds* is asked again when the
 * answer arrives: one that lands after a collapse adds nothing to nodes no longer drawn.
 */
export const addEdgesAmong = async (
  drawnIds: () => readonly string[],
  addEdge: (edge: { source: string; target: string; connType: string }) => void,
  request: typeof fetch = fetch,
): Promise<void> => {
  const among = await fetchAssuranceEdgesAmong(drawnIds(), request)
  const drawn = new Set(drawnIds())
  for (const edge of among) {
    if (!drawn.has(edge.source_id) || !drawn.has(edge.target_id)) continue
    addEdge({ source: edge.source_id, target: edge.target_id, connType: edge.conn_type })
  }
}
