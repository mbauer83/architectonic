import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import { accessRoutes } from './accessRoutes'
import { administrationRedirect, administrationRoutes } from './administrationRoutes'
import { assuranceGuard, assuranceRoutes } from './assuranceRoutes'
import { readAssuranceStatus } from '../composables/useAssuranceStatus'
import { isCleared } from '../components/AssuranceStoreStatus.helpers'
import { modelRoutes } from './modelRoutes'
import { loadAccess } from '../composables/useAccess'
import { engagementBase } from '../../adapters/http/apiAddress'
import { navigationFrom } from './engagementAddress'

/**
 * Matches everything left. Without it an unserved address renders the chrome and an empty <main>,
 * which reads as a broken page rather than a wrong one. Declared apart from the two area tables so
 * a check over "the addresses this application serves" can exclude it: it matches every string, and
 * counting it would make every dead link look live.
 */
export const notFoundRoute: RouteRecordRaw = {
  path: '/:pathMatch(.*)*',
  component: () => import('../views/NotFoundView.vue'),
}

export const router = createRouter({
  // Every address of this application is under its engagement, where the page's address names one.
  history: createWebHistory(`${engagementBase()}/`),
  // Assurance is enabled-gated and separate from the model nav; the catch-all is last, so a real
  // address is never shadowed by it.
  routes: [
    ...modelRoutes, ...assuranceRoutes, ...accessRoutes,
    // Each section of Administration asks again what the caller administers before it opens.
    ...administrationRoutes((reach) => async () => administrationRedirect(await loadAccess().catch(() => null), reach)),
    notFoundRoute,
  ],
})

// Where accounts are served, nothing but the login page is shown to a reader who has not logged in.
// The server refuses every request such a reader makes; this keeps them from pages that would only
// show those refusals, and remembers where they were going.
// Several engagements and an address that names none: the same page of the first the reader may open —
// a new document, because the router's base, and every address this page would request, changes.
router.beforeEach(async (to) => navigationFrom(
  await loadAccess().catch(() => null), to, (address) => window.location.replace(address),
))

// A reader the server says is not cleared for the assurance store is shown where to ask for clearance,
// never an assurance page whose every request would be refused. Asked only on the way to one.
router.beforeEach(async (to) => (
  to.meta.assurance === true ? assuranceGuard(true, isCleared(await readAssuranceStatus())) : undefined
))
