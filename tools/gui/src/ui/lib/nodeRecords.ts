/**
 * The whole records of several assurance nodes, read by id.
 *
 * The node list answers rows — what names a node — and leaves out what describes it: its attributes,
 * its text. A view that needs those for many nodes at once (the GRC wizard reads each risk's
 * treatment and each obligation's citation) reads them here, one request per batch of ids, rather
 * than one request per node or a wider row for every node of every list.
 */
import { apiUrl } from '../../adapters/http/apiAddress'

/** How many ids one read takes (`src.application.assurance.node_listing.RECORDS_PER_READ`). */
export const RECORDS_PER_READ = 50

const LOCKED = 423

/** What a record carries beyond its row, as far as a caller here reads it. */
export interface NodeRecord {
  readonly node_id: string
  readonly attributes_json: string
  readonly content_text: string
}

export type NodeRecordsRead =
  | { readonly state: 'read', readonly records: ReadonlyMap<string, NodeRecord> }
  | { readonly state: 'locked' }
  | { readonly state: 'failed', readonly status: number }

/** Fetches one batch; `fetch` unless a test supplies its own. */
export type RecordsFetcher = (input: string) => Promise<Response>

function batches(ids: readonly string[]): string[][] {
  const unique = [...new Set(ids)]
  return Array.from({ length: Math.ceil(unique.length / RECORDS_PER_READ) }, (_, index) =>
    unique.slice(index * RECORDS_PER_READ, (index + 1) * RECORDS_PER_READ))
}

function batchUrl(ids: readonly string[]): string {
  const query = new URLSearchParams(ids.map((id) => ['node_id', id]))
  return apiUrl(`/api/assurance/node-records?${query.toString()}`)
}

/**
 * The records of `ids` the reader may see, by node id. An id the reader may not see is simply not in
 * the map, as the server lists it under `not_found`. A batch that does not answer `ok` is the outcome,
 * so a locked store reads as locked rather than as nodes without attributes.
 */
export async function fetchNodeRecords(
  ids: readonly string[],
  fetchBatch: RecordsFetcher = (input) => fetch(input),
): Promise<NodeRecordsRead> {
  const records = new Map<string, NodeRecord>()
  for (const batch of batches(ids)) {
    const response = await fetchBatch(batchUrl(batch))
    if (!response.ok) {
      return response.status === LOCKED ? { state: 'locked' } : { state: 'failed', status: response.status }
    }
    const body = await response.json() as { records: readonly NodeRecord[] }
    for (const record of body.records) records.set(record.node_id, record)
  }
  return { state: 'read', records }
}
