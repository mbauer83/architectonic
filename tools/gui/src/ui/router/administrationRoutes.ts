/**
 * The administration area's sections, as data: each section's address, its page, its heading in the
 * area's own navigation, and whether it needs the deployment's administration or any.
 *
 * One table makes the navigation and the routes agree, and lets the router refuse a section the caller
 * does not administer: an engagement admin who types the address of Accounts is taken to the overview,
 * where the server would only refuse what the page asks.
 */
import type { NavigationGuardWithThis, RouteLocationRaw, RouteRecordRaw, RouteRecordSingleView } from 'vue-router'
import type { AccessState } from '../../domain/schemas/access'
import { administrationScope, type AdministrationScope } from '../../domain/accessRoles'
import { ADMINISTRATION_ADDRESSES, type AdministrationSection } from './accountAddresses'

/** Who a section is for: system administrators only, or anyone who administers something. */
export type SectionReach = 'deployment' | 'any'

export interface SectionEntry {
  readonly section: AdministrationSection
  readonly label: string
  readonly group: 'People' | 'Access' | 'Records' | 'Credentials' | 'Deployment' | null
  readonly reach: SectionReach
  readonly page: RouteRecordSingleView['component']
}

export const SECTIONS: readonly SectionEntry[] = [
  { section: 'overview', label: 'Overview', group: null, reach: 'any',
    page: () => import('../views/administration/AdministrationOverview.vue') },
  { section: 'accounts', label: 'Accounts', group: 'People', reach: 'deployment',
    page: () => import('../views/administration/AccountsPage.vue') },
  { section: 'groups', label: 'Groups', group: 'People', reach: 'any',
    page: () => import('../views/administration/GroupsPage.vue') },
  { section: 'roles', label: 'Roles', group: 'Access', reach: 'any',
    page: () => import('../views/administration/RolesPage.vue') },
  { section: 'policies', label: 'Policies', group: 'Access', reach: 'deployment',
    page: () => import('../views/administration/PoliciesPage.vue') },
  { section: 'checkAccess', label: 'Check access', group: 'Access', reach: 'any',
    page: () => import('../views/administration/CheckAccessPage.vue') },
  { section: 'log', label: 'Decision log', group: 'Records', reach: 'deployment',
    page: () => import('../views/administration/DecisionLogPage.vue') },
  { section: 'changes', label: 'Changes', group: 'Records', reach: 'any',
    page: () => import('../views/administration/ChangesPage.vue') },
  { section: 'tokens', label: 'Tokens', group: 'Credentials', reach: 'deployment',
    page: () => import('../views/administration/TokensPage.vue') },
  { section: 'apps', label: 'Connected apps', group: 'Credentials', reach: 'deployment',
    page: () => import('../views/administration/ConnectedAppsPage.vue') },
  { section: 'engagements', label: 'Engagements', group: 'Deployment', reach: 'deployment',
    page: () => import('../views/administration/EngagementsPage.vue') },
  { section: 'spaces', label: 'Spaces', group: 'Deployment', reach: 'deployment',
    page: () => import('../views/administration/SpacesPage.vue') },
  { section: 'systemAdministrators', label: 'System administrators', group: 'Deployment', reach: 'deployment',
    page: () => import('../views/administration/SystemAdministratorsPage.vue') },
  { section: 'signIn', label: 'Sign-in and network', group: 'Deployment', reach: 'deployment',
    page: () => import('../views/administration/SignInSettingsPage.vue') },
  { section: 'mail', label: 'E-mail', group: 'Deployment', reach: 'deployment',
    page: () => import('../views/administration/MailPage.vue') },
  { section: 'assurance', label: 'Assurance store', group: 'Deployment', reach: 'deployment',
    page: () => import('../views/administration/AssuranceStorePage.vue') },
]

/** Whether a caller who administers `scope` may open a section of `reach`. */
export const opens = (scope: AdministrationScope | null, reach: SectionReach): boolean =>
  scope !== null && (reach === 'any' || scope.kind === 'deployment')

/** The sections of the navigation a caller sees, in order. */
export const sectionsFor = (scope: AdministrationScope | null): readonly SectionEntry[] =>
  SECTIONS.filter((entry) => opens(scope, entry.reach))

/**
 * Where a navigation into the area goes instead: the model's start page for someone who administers
 * nothing, the overview for a section the caller may not open; `true` to let it through.
 */
export const administrationRedirect = (access: AccessState | null, reach: SectionReach): RouteLocationRaw | true => {
  const scope = administrationScope(access)
  if (scope === null) return { path: '/' }
  return opens(scope, reach) ? true : { path: ADMINISTRATION_ADDRESSES.overview }
}

export const administrationRoutes = (
  guard: (reach: SectionReach) => NavigationGuardWithThis<undefined>,
): RouteRecordRaw[] => [{
  path: ADMINISTRATION_ADDRESSES.overview,
  component: () => import('../views/administration/AdministrationLayout.vue'),
  children: SECTIONS.map((entry) => ({
    path: entry.section === 'overview' ? '' : ADMINISTRATION_ADDRESSES[entry.section],
    component: entry.page,
    beforeEnter: guard(entry.reach),
  })),
}]
