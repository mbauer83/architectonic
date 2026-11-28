/**
 * Where this page reaches the backend: the one place an API address is made.
 *
 * A backend may serve several engagements, each at `/e/<engagement>/…` — its pages, its API and its
 * event stream alike. Which engagement a page is about is in the page's own address, and every request
 * the page makes carries the same prefix. Nothing else chooses it: no stored selection, no header.
 *
 * So no module writes an `/api/…` address of its own. It asks `apiUrl`, which puts the page's engagement
 * in front, and a lint rule refuses the literal anywhere but here (`eslint.config.js`). A page at an
 * address without an engagement gets the plain address back, which is every page of a backend that serves
 * one.
 */

const ENGAGEMENT_ADDRESS = /^\/e\/([A-Za-z0-9][A-Za-z0-9._-]{0,63})(?:\/|$)/

/** The engagement the address `pathname` is under, or null where it names none. */
export const engagementIn = (pathname: string): string | null =>
  ENGAGEMENT_ADDRESS.exec(pathname)?.[1] ?? null

/** The engagement this page is about, or null where its address names none — or where there is no
 *  page at all, as when an address is built outside a browser. */
export const currentEngagement = (): string | null =>
  typeof window === 'undefined' ? null : engagementIn(window.location.pathname)

/** What every address of the engagement called `name` begins with; empty for none. */
export const engagementBase = (name: string | null = currentEngagement()): string =>
  name === null ? '' : `/e/${name}`

/**
 * `path` — an address of the backend beginning with `/api/`, `/admin/api/` or `/mcp/` — as this page
 * reaches it: under the page's engagement where it has one.
 */
export const apiUrl = (path: string): string => engagementBase() + path

/** `pathname` without the engagement it is under: the address the backend's own tables know it by. */
export const withoutEngagement = (pathname: string): string => {
  const name = engagementIn(pathname)
  return name === null ? pathname : pathname.slice(engagementBase(name).length) || '/'
}
