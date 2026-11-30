/**
 * The access area's routes, as data, and the rule that sends a reader to the login page.
 *
 * Apart from `index.ts` for the reason the other route tables are: importing that module builds a
 * router, which needs a `window`.
 */
import type { RouteLocationRaw, RouteRecordRaw } from 'vue-router'
import type { AccessState } from '../../domain/schemas/access'
import {
  CHANGE_PASSWORD_PATH, LOGIN_PATH, SET_PASSWORD_PATH, mustLogIn, mustReplacePassword,
} from '../composables/useAccess'
import { ACCOUNT_ADDRESSES } from './accountAddresses'

export const accessRoutes: RouteRecordRaw[] = [
  { path: LOGIN_PATH, component: () => import('../views/LoginView.vue') },
  { path: SET_PASSWORD_PATH, component: () => import('../views/SetPasswordView.vue') },
  {
    // One tab per need, each its own address (acceptance SS.1); the children name absolute addresses.
    path: ACCOUNT_ADDRESSES.profile,
    component: () => import('../views/account/AccountView.vue'),
    children: [
      { path: '', component: () => import('../views/account/AccountProfileTab.vue') },
      { path: CHANGE_PASSWORD_PATH, component: () => import('../views/ChangePasswordView.vue') },
      { path: ACCOUNT_ADDRESSES.sessions, component: () => import('../views/account/AccountSessionsTab.vue') },
      { path: ACCOUNT_ADDRESSES.tokens, component: () => import('../views/AccessTokensView.vue') },
      { path: ACCOUNT_ADDRESSES.apps, component: () => import('../views/account/AccountAppsTab.vue') },
      { path: ACCOUNT_ADDRESSES.agent, component: () => import('../views/account/AccountAgentTab.vue') },
      { path: ACCOUNT_ADDRESSES.can, component: () => import('../views/account/AccountCanTab.vue') },
    ],
  },
  { path: '/oauth/consent', component: () => import('../views/OAuthConsentView.vue') },
]

/**
 * Where a navigation to `path` goes instead, or `true` to let it through.
 *
 * A reader who must log in is sent to the login page with the address they asked for. A reader who is
 * logged in is taken away from the login page. A single-user installation has no accounts, so every
 * page of this area leads home there: the token page would have nothing to show but a refusal.
 *
 * The page a password link leads to is open to a reader who has not logged in: it is how someone
 * without a password gets one. A reader whose password somebody else chose is taken to the page that
 * replaces it from everywhere else, because the server refuses them everything else.
 */
const OPEN_WITHOUT_LOGIN: readonly string[] = [LOGIN_PATH, SET_PASSWORD_PATH]
const OPEN_BEFORE_REPLACING: readonly string[] = [CHANGE_PASSWORD_PATH, SET_PASSWORD_PATH]

export const loginRedirect = (
  access: AccessState | null, path: string, fullPath: string,
): RouteLocationRaw | true => {
  // Unreadable: let the navigation through; the shell says what it cannot reach.
  if (access === null) return true
  if (mustLogIn(access)) {
    return OPEN_WITHOUT_LOGIN.includes(path) ? true : { path: LOGIN_PATH, query: { next: fullPath } }
  }
  if (mustReplacePassword(access)) return OPEN_BEFORE_REPLACING.includes(path) ? true : { path: CHANGE_PASSWORD_PATH }
  const ofThisArea = accessRoutes.some((route) => route.path === path)
    || path.startsWith(`${ACCOUNT_ADDRESSES.profile}/`) || path === ACCOUNT_ADDRESSES.profile
  return path === LOGIN_PATH || (access.mode === 'none' && ofThisArea) ? { path: '/' } : true
}
