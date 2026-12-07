import { parseDiagramLocalId } from '../../domain/diagramLocalIds'
import { apiUrl, withoutEngagement } from './apiAddress'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import { Effect, Schema, ParseResult } from 'effect'
import { NetworkError, NotFoundError } from '../../domain/errors'
import { TIMEOUT_BUDGET_MS, timeoutBudgetForPath } from './routeTimeoutPolicy'
import { LARGEST_PAGE, walkEveryPage, walkEveryPageFrom, type EveryPage, type PageEnvelope } from './pageWalk'

// Shared HTTP transport for the REST adapters: URL building, timeout-bounded fetch,
// and schema-decoded JSON verbs. Adapter files compose these; error mapping to the
// typed domain errors happens here, once.
//
// The abort budget is derived from the request path, not passed in by the caller. Three call
// sites used to pass a longer budget by hand for viewpoint execution while every other
// long-running route silently kept the generic one — and the dev proxy had made its own,
// different set of exceptions. Deriving it means the classification in `routeTimeoutPolicy`
// is the only place the decision exists, and a renamed route carries its budget with it.

export const REQUEST_TIMEOUT_MS = TIMEOUT_BUDGET_MS.default ?? 10000

export const buildUrl = (
  path: string,
  params?: Readonly<Record<string, string | number | boolean | readonly string[] | undefined>>,
  adminPath?: boolean,
): string => {
  const url = new URL(apiUrl((adminPath ? '/admin/api' : '/api') + path), window.location.origin)
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v === undefined) continue
      // An array becomes the *repeated* key FastAPI reads a `list[str]` query parameter from —
      // `?print=a&print=b`, not one comma-joined value. Joining is what the other list-valued reads
      // here do (`domains`, `entity_types`), and it is right for them because those routes declare a
      // single comma-separated string; a route declaring a list would receive one member named
      // "a,b". So the shape follows what the route declares, and both shapes are expressible.
      // `typeof v === 'object'` rather than `Array.isArray(v)`: the latter narrows a
      // `readonly string[]` to `any[]`, which makes every member an `any` and needs a cast on the
      // other branch to put the type back. `typeof` narrows both branches of the union properly, so
      // the members stay strings and neither branch asserts anything.
      if (typeof v === 'object') v.forEach((member) => url.searchParams.append(k, member))
      else url.searchParams.set(k, String(v))
    }
  }
  return url.toString()
}

/**
 * Where to read the entity `id` from, or one of its subresources (`/neighbors`).
 *
 * Turning identity into an address is this adapter's job, and there are two addresses because there
 * are two kinds of thing. An ordinary artifact is a member of the entity collection. A construct a
 * diagram owns is a sub-entity of that diagram, and *must* be addressed there: its identifier
 * contains a slash (`…#nodes/g11`), a slash ends a URL path segment, and an encoded one is decoded
 * back by the server before routing — so the flat address matches no route and answers 404. A
 * subresource hangs off whichever of the two the entity has, so no caller spells either again.
 */
export const entityAddress = (
  id: string,
  subresource = '',
  params?: Parameters<typeof buildUrl>[1],
): string => {
  const local = parseDiagramLocalId(id)
  const path = local === null
    ? `/entities/${encodeIdentitySegment(id)}`
    : `/diagrams/${encodeIdentitySegment(local.diagramId)}`
      + `/entities/${encodeIdentitySegment(local.entityType)}`
      + `/${encodeIdentitySegment(local.localId)}`
  return buildUrl(`${path}${subresource}`, params)
}

/** The abort budget for a URL, from its path's timeout class. `null` means never abort. */
const budgetFor = (url: string): number | null => {
  try {
    return timeoutBudgetForPath(withoutEngagement(new URL(url, window.location.origin).pathname))
  } catch {
    return REQUEST_TIMEOUT_MS
  }
}

export const fetchWithTimeout = async (url: string, init?: RequestInit): Promise<Response> => {
  const timeoutMs = budgetFor(url)
  const controller = new AbortController()
  const timeout =
    timeoutMs === null
      ? undefined
      : window.setTimeout(
          () => controller.abort(new DOMException(`Timed out after ${timeoutMs}ms`, 'TimeoutError')),
          timeoutMs,
        )
  try {
    return await fetch(url, { ...init, signal: controller.signal })
  } catch (error) {
    console.error('HTTP request failed', {
      url,
      method: init?.method ?? 'GET',
      timeoutMs,
      error,
    })
    throw error
  } finally {
    if (timeout !== undefined) window.clearTimeout(timeout)
  }
}

export const fetchJson = <A, I>(
  url: string,
  schema: Schema.Schema<A, I>,
): Effect.Effect<A, NetworkError | ParseResult.ParseError> =>
  Effect.tryPromise({
    try: async () => {
      const resp = await fetchWithTimeout(url)
      if (resp.status === 404) throw new NotFoundError({ id: url })
      if (!resp.ok) throw new NetworkError({ status: resp.status, message: resp.statusText })
      return resp.json() as Promise<unknown>
    },
    catch: (e) =>
      e instanceof NetworkError ? e : new NetworkError({ status: 0, message: String(e) }),
  }).pipe(Effect.flatMap(Schema.decodeUnknown(schema)))

/** What a paged read answers: some items, and the cursor that continues them — null, or absent on a
 *  null-omitting read, on the last page. */
interface PageOf {
  readonly items: readonly unknown[]
  readonly next_cursor?: string | null
}

type UrlParams = Readonly<Record<string, string | number | boolean | readonly string[] | undefined>>

/**
 * Every page of a paged read, as one: the first page's envelope, carrying every page's items and no
 * cursor. For a port method whose callers want the whole collection — a facet count, a picker. The
 * walk is `pageWalk`'s, the one a view runs too; this decodes what it gathered, once.
 */
const withoutCursor = ({ next_cursor: _cursor, ...rest }: PageEnvelope<unknown>): object => rest
const cursorOf = (page: PageEnvelope<unknown>): object =>
  'next_cursor' in page ? { next_cursor: page.next_cursor } : {}

const decodeEveryPage = <A extends PageOf, I>(
  request: () => Promise<EveryPage<unknown, PageEnvelope<unknown>>>,
  schema: Schema.Schema<A, I>,
): Effect.Effect<A, NetworkError | ParseResult.ParseError> =>
  Effect.tryPromise({
    try: request,
    catch: (e) => new NetworkError({ status: 0, message: String(e) }),
  }).pipe(
    // The last page's cursor, in the form the route serves it: a null-omitting route leaves it absent,
    // and its schema refuses a null there.
    Effect.flatMap((walk) => walk.ok
      ? Effect.succeed({ ...withoutCursor(walk.envelope), items: walk.items, ...cursorOf(walk.last) })
      : Effect.fail(new NetworkError({ status: walk.status, message: `HTTP ${walk.status}` }))),
    Effect.flatMap(Schema.decodeUnknown(schema)),
  )

export const fetchEveryPage = <A extends PageOf, I>(path: string, params: UrlParams, schema: Schema.Schema<A, I>) =>
  decodeEveryPage(() => walkEveryPage<unknown>(buildUrl(path, params), (url) => fetchWithTimeout(url)), schema)

const jsonPost = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

/** Walk a read whose filters and pagination both travel in a JSON body. */
export const postEveryPage = <A extends PageOf, I>(
  path: string, body: Readonly<Record<string, unknown>>, schema: Schema.Schema<A, I>,
) => decodeEveryPage(() => {
  const url = buildUrl(path)
  return walkEveryPageFrom<unknown>((cursor) =>
    fetchWithTimeout(url, jsonPost({ ...body, limit: LARGEST_PAGE, cursor: cursor ?? undefined })),
  )
}, schema)

export const fetchJsonNotFound = <A, I>(
  url: string,
  schema: Schema.Schema<A, I>,
  id: string,
): Effect.Effect<A, NetworkError | ParseResult.ParseError | NotFoundError> =>
  Effect.tryPromise({
    try: async () => {
      const resp = await fetchWithTimeout(url)
      if (resp.status === 404) throw new NotFoundError({ id })
      if (!resp.ok) throw new NetworkError({ status: resp.status, message: resp.statusText })
      return resp.json() as Promise<unknown>
    },
    catch: (e) => {
      if (e instanceof NotFoundError || e instanceof NetworkError) return e
      return new NetworkError({ status: 0, message: String(e) })
    },
  }).pipe(Effect.flatMap(Schema.decodeUnknown(schema)))

export const fetchText = (url: string): Effect.Effect<string, NetworkError> =>
  Effect.tryPromise({
    try: async () => {
      const resp = await fetchWithTimeout(url)
      if (!resp.ok) throw new NetworkError({ status: resp.status, message: resp.statusText })
      return resp.text()
    },
    catch: (e) => e instanceof NetworkError ? e : new NetworkError({ status: 0, message: String(e) }),
  })

export const postJson = <A, I>(
  url: string,
  body: unknown,
  schema: Schema.Schema<A, I>,
): Effect.Effect<A, NetworkError | ParseResult.ParseError> =>
  Effect.tryPromise({
    try: async () => {
      const resp = await fetchWithTimeout(url, jsonPost(body))
      if (!resp.ok) {
        const text = await resp.text().catch(() => resp.statusText)
        throw new NetworkError({ status: resp.status, message: text })
      }
      return resp.json() as Promise<unknown>
    },
    catch: (e) =>
      e instanceof NetworkError ? e : new NetworkError({ status: 0, message: String(e) }),
  }).pipe(Effect.flatMap(Schema.decodeUnknown(schema)))

export const putJson = <A, I>(
  url: string,
  body: unknown,
  schema: Schema.Schema<A, I>,
): Effect.Effect<A, NetworkError | ParseResult.ParseError> =>
  Effect.tryPromise({
    try: async () => {
      const resp = await fetchWithTimeout(url, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!resp.ok) {
        const text = await resp.text().catch(() => resp.statusText)
        throw new NetworkError({ status: resp.status, message: text })
      }
      return resp.json() as Promise<unknown>
    },
    catch: (e) =>
      e instanceof NetworkError ? e : new NetworkError({ status: 0, message: String(e) }),
  }).pipe(Effect.flatMap(Schema.decodeUnknown(schema)))

export const patchJson = <A, I>(
  url: string,
  body: unknown,
  schema: Schema.Schema<A, I>,
): Effect.Effect<A, NetworkError | ParseResult.ParseError> =>
  Effect.tryPromise({
    try: async () => {
      const resp = await fetchWithTimeout(url, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!resp.ok) {
        const text = await resp.text().catch(() => resp.statusText)
        throw new NetworkError({ status: resp.status, message: text })
      }
      return resp.json() as Promise<unknown>
    },
    catch: (e) =>
      e instanceof NetworkError ? e : new NetworkError({ status: 0, message: String(e) }),
  }).pipe(Effect.flatMap(Schema.decodeUnknown(schema)))

/**
 * A deletion that reports nothing.
 *
 * Separate from `deleteReq` rather than a flag on it: a 204 has no body, so decoding one is not a
 * schema the caller can choose — it is a different exchange. The dry-run form, which *does* answer
 * with its plan, keeps `deleteReq`.
 */
export const deleteNoContent = (url: string): Effect.Effect<void, NetworkError> =>
  Effect.tryPromise({
    try: async () => {
      const resp = await fetchWithTimeout(url, { method: 'DELETE' })
      if (!resp.ok) {
        const text = await resp.text().catch(() => resp.statusText)
        throw new NetworkError({ status: resp.status, message: text })
      }
    },
    catch: (e) =>
      e instanceof NetworkError ? e : new NetworkError({ status: 0, message: String(e) }),
  })

/**
 * A PUT answered with 204. `headers` are added to the JSON content type — the operator header a
 * process-level operation requires is the case it exists for. The body is sent and never echoed:
 * a failure carries the server's envelope, which never repeats what was sent.
 */
export const putNoContent = (
  url: string,
  body: unknown,
  headers: Readonly<Record<string, string>> = {},
): Effect.Effect<void, NetworkError> =>
  Effect.tryPromise({
    try: async () => {
      const resp = await fetchWithTimeout(url, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', ...headers },
        body: JSON.stringify(body),
      })
      if (!resp.ok) {
        const text = await resp.text().catch(() => resp.statusText)
        throw new NetworkError({ status: resp.status, message: text })
      }
    },
    catch: (e) =>
      e instanceof NetworkError ? e : new NetworkError({ status: 0, message: String(e) }),
  })

export const deleteReq = <A, I>(
  url: string,
  schema: Schema.Schema<A, I>,
): Effect.Effect<A, NetworkError | ParseResult.ParseError> =>
  Effect.tryPromise({
    try: async () => {
      const resp = await fetchWithTimeout(url, { method: 'DELETE' })
      if (!resp.ok) {
        const text = await resp.text().catch(() => resp.statusText)
        throw new NetworkError({ status: resp.status, message: text })
      }
      return resp.json() as Promise<unknown>
    },
    catch: (e) =>
      e instanceof NetworkError ? e : new NetworkError({ status: 0, message: String(e) }),
  }).pipe(Effect.flatMap(Schema.decodeUnknown(schema)))

