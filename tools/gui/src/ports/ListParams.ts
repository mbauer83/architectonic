import type { RepoScope } from './ModelRepository'

/** What a list read narrows and orders by, and which page of it to answer. */
export interface ListParams {
  readonly domain?: string
  readonly artifactType?: string
  readonly status?: string
  readonly scope?: RepoScope
  readonly limit?: number
  /** The `next_cursor` of the page before; omitted for the first page. */
  readonly cursor?: string
  readonly group?: string
  readonly metaOntology?: string
  /** Server-side ordering over the whole filtered population, applied before the page slice. */
  readonly sort?: string
  readonly order?: 'asc' | 'desc'
}
