import { DecisionPageSchema, ReadCountPageSchema } from '../../domain/schemas/accessAdministration'
import type { Decision, ReadCount } from '../../domain/schemas/accessAdministration'
import { decoded, request } from './accessClient'
import { buildUrl } from './httpTransport'

/**
 * The decision log over HTTP: every write, administration and refusal, newest first, and how often each
 * account read each place. Personal data, for system administrators only.
 *
 * Read a page at a time: the log grows with every request, so the page asks for the next page when the
 * reader does, never for all of it.
 */

export interface DecisionFilter {
  readonly principal?: string
  readonly outcome?: 'allow' | 'deny'
  readonly operation?: string
  readonly from?: number
  readonly to?: number
}

export interface Page<T> {
  readonly items: readonly T[]
  readonly next: string | null
  readonly total: number
}

const PAGE = 100

export const decisionPage = async (filter: DecisionFilter, cursor: string | null = null): Promise<Page<Decision>> => {
  const page = await decoded(await request(buildUrl('/access/decisions', {
    ...filter, limit: PAGE, cursor: cursor ?? undefined,
  }, true), 'GET'), DecisionPageSchema)
  return { items: page.items, next: page.next_cursor, total: page.total }
}

export const readCountPage = async (
  days: number, principal?: string, cursor: string | null = null,
): Promise<Page<ReadCount>> => {
  const page = await decoded(await request(buildUrl('/access/read-counts', {
    days, principal, limit: PAGE * 2, cursor: cursor ?? undefined,
  }, true), 'GET'), ReadCountPageSchema)
  return { items: page.items, next: page.next_cursor, total: page.total }
}
