/**
 * What every request this page makes to its own backend carries, and what it does when the backend
 * no longer knows who is asking.
 *
 * A backend that serves accounts accepts a state-changing request from a browser session only with
 * the header a page of another origin cannot send. Requests are made in many places — the transport
 * in this directory, and views that call `fetch` themselves — so the header is attached where they
 * all pass: `window.fetch`, wrapped once at start-up. Only same-origin requests are touched, so the
 * header never leaves for another host.
 *
 * A 401 from the API means the session ended (idle, expired, the account disabled). The page says so
 * once, through `onUnauthenticated`, and the shell takes the reader to the login page.
 *
 * A 403 on a state-changing request means the server refused an action the page offered — the caller's
 * roles changed while it was open. It is reported through `onRefused`, so the page can re-read what the
 * caller may do and say so.
 */

export const REQUEST_HEADER = 'X-Arch-Request'

const STATE_CHANGING = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])
const API_PATH = /^\/(api|admin\/api)\//

type Fetch = typeof window.fetch

const urlOf = (input: RequestInfo | URL): URL =>
  new URL(input instanceof Request ? input.url : String(input), window.location.origin)

const methodOf = (input: RequestInfo | URL, init?: RequestInit): string =>
  (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase()

type Report = (path: string) => void

/** `fetch`, attaching the request header to this origin's state-changing requests and reporting a 401,
 *  and a 403 on such a request. */
export const withSameOriginRules = (
  inner: Fetch, onUnauthenticated: Report, onRefused: Report = () => undefined,
): Fetch =>
  async (input, init) => {
    const url = urlOf(input)
    const sameOrigin = url.origin === window.location.origin
    if (!sameOrigin || !STATE_CHANGING.has(methodOf(input, init))) {
      const response = await inner(input, init)
      if (sameOrigin && response.status === 401 && API_PATH.test(url.pathname)) onUnauthenticated(url.pathname)
      return response
    }
    const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined))
    headers.set(REQUEST_HEADER, '1')
    const response = await inner(input, { ...init, headers })
    if (response.status === 401 && API_PATH.test(url.pathname)) onUnauthenticated(url.pathname)
    if (response.status === 403 && API_PATH.test(url.pathname)) onRefused(url.pathname)
    return response
  }

/** Wrap `window.fetch` once, before anything requests. */
export const installSameOriginRules = (onUnauthenticated: Report, onRefused: Report): void => {
  window.fetch = withSameOriginRules(window.fetch.bind(window), onUnauthenticated, onRefused)
}
