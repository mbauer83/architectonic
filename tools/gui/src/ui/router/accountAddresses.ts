/**
 * Where a signed-in user's own account and the administration area live: one address per tab and per
 * section, named once so the account menu, the router and the pages that link to each other agree.
 *
 * `/administration`, not `/admin`: the backend's own administration API is under `/admin/api`.
 */
export const ACCOUNT_ADDRESSES = {
  profile: '/account',
  password: '/account/password',
  sessions: '/account/sessions',
  tokens: '/account/tokens',
  apps: '/account/apps',
  agent: '/account/agent',
  can: '/account/can',
} as const

export type AccountTab = keyof typeof ACCOUNT_ADDRESSES

export const ADMINISTRATION_ADDRESSES = {
  overview: '/administration',
  accounts: '/administration/accounts',
  groups: '/administration/groups',
  roles: '/administration/roles',
  policies: '/administration/policies',
  log: '/administration/log',
  checkAccess: '/administration/check-access',
  changes: '/administration/changes',
  tokens: '/administration/tokens',
  apps: '/administration/connected-apps',
  systemAdministrators: '/administration/system-administrators',
  signIn: '/administration/sign-in',
  mail: '/administration/mail',
  engagements: '/administration/engagements',
  spaces: '/administration/spaces',
  assurance: '/administration/assurance-store',
} as const

export type AdministrationSection = keyof typeof ADMINISTRATION_ADDRESSES
