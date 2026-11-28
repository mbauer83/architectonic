/**
 * The access area's routes, as data, and the rule that sends a reader to the login page.
 *
 * Apart from `index.ts` for the reason the other route tables are: importing that module builds a
 * router, which needs a `window`.
 */
import type { RouteLocationRaw, RouteRecordRaw } from 'vue-router'
import type { AccessState } from '../../domain/schemas/access'
import { LOGIN_PATH, mustLogIn } from '../composables/useAccess'

export const accessRoutes: RouteRecordRaw[] = [
  { path: LOGIN_PATH, component: () => import('../views/LoginView.vue') },
  { path: '/access/tokens', component: () => import('../views/AccessTokensView.vue') },
  { path: '/oauth/consent', component: () => import('../views/OAuthConsentView.vue') },
]

/**
 * Where a navigation to `path` goes instead, or `true` to let it through.
 *
 * A reader who must log in is sent to the login page with the address they asked for. A reader who is
 * logged in is taken away from the login page. A single-user installation has no accounts, so every
 * page of this area leads home there: the token page would have nothing to show but a refusal.
 */
export const loginRedirect = (
  access: AccessState | null, path: string, fullPath: string,
): RouteLocationRaw | true => {
  // Unreadable: let the navigation through; the shell says what it cannot reach.
  if (access === null) return true
  if (mustLogIn(access)) return path === LOGIN_PATH ? true : { path: LOGIN_PATH, query: { next: fullPath } }
  const ofThisArea = accessRoutes.some((route) => route.path === path)
  return path === LOGIN_PATH || (access.mode === 'none' && ofThisArea) ? { path: '/' } : true
}
