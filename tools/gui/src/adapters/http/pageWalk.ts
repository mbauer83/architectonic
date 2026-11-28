/**
 * Every item of a paged collection, read by following its cursor.
 *
 * A read that grows with the model answers one page — `{items, next_cursor, total}` — and a caller
 * that needs the whole collection (a wizard's node list, a graph's edges, a port method's facet
 * count) walks the pages at the largest size the server serves. This is the one walk: a view calls it
 * directly, and the transport's `fetchEveryPage` runs it and decodes what it gathered, so a page is
 * never mistaken for the whole and no caller re-implements the cursor.
 */

/** The largest page the server serves (`src.domain.paging.MAX_LIMIT`). */
export const LARGEST_PAGE = 200

export interface PageEnvelope<T> {
  readonly items: readonly T[]
  /** Null — or absent, on a route that omits nulls — on the last page. */
  readonly next_cursor?: string | null
  readonly total: number
}

/** The outcome of a walk: the first page's envelope fields, every item, and the last page as served (whose
 *  cursor says, in the route's own form — null or absent — that nothing follows); or the status that
 *  stopped it. */
export type EveryPage<T, Envelope> =
  | { readonly ok: true, readonly status: number, readonly items: T[], readonly envelope: Envelope,
      readonly last: Envelope }
  | { readonly ok: false, readonly status: number }

/** Fetches one page; `fetch` unless a test supplies its own. */
export type PageFetcher = (input: string) => Promise<Response>

/** How a page's items are read when they are not the items as served: resolved against the page's
 *  own envelope (a finding's message key against that page's `messages`). */
export type ItemsOf<T, Envelope> = (page: Envelope) => readonly T[]

const fetchFromServer: PageFetcher = (input) => fetch(input)

function pageUrl(url: string, cursor: string | null): string {
  const [path, query = ''] = url.split('?', 2)
  const params = new URLSearchParams(query)
  params.set('limit', String(LARGEST_PAGE))
  if (cursor !== null) params.set('cursor', cursor)
  return `${path}?${params.toString()}`
}

/**
 * Walk `url`'s pages from the first to the last, reading each page's items through `itemsOf`. A page
 * that does not answer `ok` stops the walk and its status is the outcome, so a locked store (423)
 * reads as locked, never as an empty collection.
 */
export async function walkEveryPageOf<T, Envelope extends PageEnvelope<unknown>>(
  url: string,
  itemsOf: ItemsOf<T, Envelope>,
  fetchPage: PageFetcher = fetchFromServer,
): Promise<EveryPage<T, Envelope>> {
  const first = await fetchPage(pageUrl(url, null))
  if (!first.ok) return { ok: false, status: first.status }
  const envelope = await first.json() as Envelope
  const items: T[] = [...itemsOf(envelope)]
  let last = envelope
  let cursor = envelope.next_cursor ?? null
  while (cursor !== null) {
    const resp = await fetchPage(pageUrl(url, cursor))
    if (!resp.ok) return { ok: false, status: resp.status }
    last = await resp.json() as Envelope
    items.push(...itemsOf(last))
    cursor = last.next_cursor ?? null
  }
  return { ok: true, status: first.status, items, envelope, last }
}

/** Walk `url`'s pages, taking each page's items as served. */
export function walkEveryPage<T, Envelope extends PageEnvelope<T> = PageEnvelope<T>>(
  url: string,
  fetchPage: PageFetcher = fetchFromServer,
): Promise<EveryPage<T, Envelope>> {
  return walkEveryPageOf<T, Envelope>(url, (page) => page.items, fetchPage)
}
