/**
 * Which engagement a page is in, and where a reader goes when the page's address names none.
 *
 * Apart from `index.ts` for the reason the route tables are: importing that module builds a router,
 * which needs a `window`.
 */
import type { RouteLocationRaw } from 'vue-router'
import type { AccessState } from '../../domain/schemas/access'
import { loginRedirect } from './accessRoutes'
import { engagementBase } from '../../adapters/http/apiAddress'

/** The address of `path` — a path of this application — within the engagement called `name`. */
export const addressIn = (name: string, path: string): string =>
  engagementBase(name) + (path.startsWith('/') ? path : `/${path}`)

/**
 * The section of the application `path` is in — its first segment — so switching engagement keeps the
 * reader's place: a diagram of one engagement is not a diagram of another, but its diagram list is.
 */
export const sectionOf = (path: string): string => `/${path.split('/').find((segment) => segment !== '') ?? ''}`

/**
 * Where the browser must go instead of showing `path`, or null to stay.
 *
 * A page's engagement is in its address. Where the address names none and the backend serves several —
 * the access state says which the reader may open, and that the answer is about none of them — the
 * reader is taken to the same page of the first one. Where exactly one is served the plain address
 * means it, and nothing moves: that is every single-engagement installation.
 */
export const engagementRedirect = (access: AccessState | null, path: string): string | null => {
  // A reader who is not logged in is listed no engagements, and logs in where they are.
  if (access === null || !access.authenticated || access.engagement !== null) return null
  const [first] = access.engagements
  return first === undefined ? null : addressIn(first, path)
}

/** Whether a reader is offered a choice of engagement at all. */
export const offersAChoice = (access: AccessState | null): boolean => (access?.engagements.length ?? 0) > 1

/**
 * What the router does with a navigation to `to`: leave for another document where the address names
 * no engagement and there are several, and otherwise what the login rule says.
 */
export const navigationFrom = (
  access: AccessState | null,
  to: { readonly path: string, readonly fullPath: string },
  leave: (address: string) => void,
): RouteLocationRaw | boolean => {
  const elsewhere = engagementRedirect(access, to.fullPath)
  if (elsewhere === null) return loginRedirect(access, to.path, to.fullPath)
  leave(elsewhere)
  return false
}
