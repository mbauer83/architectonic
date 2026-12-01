import type { AccessState, Grant } from './schemas/access'

/**
 * What the caller's roles mean in the engagement a page is about: which roles hold here, how each is
 * named, and whether — and over what — the caller administers.
 *
 * The server decides every request; this only reads the answer `GET /api/access/me` already gave, so
 * the account control and the administration area offer what the server would allow.
 */

/** The role whose holder also administers what lies inside the place it was given on. */
export const ADMIN_ROLE = 'admin'

/** The deployment-wide standing of a system administrator, recorded as a role on the whole deployment. */
export const SYSTEM_ADMINISTRATOR_ROLE = 'system-administrator'

/** What the caller administers: the whole deployment, one engagement, or nothing. */
export type AdministrationScope =
  | { readonly kind: 'deployment' }
  | { readonly kind: 'engagement', readonly engagement: string }

/** The engagement a page is about: the one its address names, or the only one there is. */
export const engagementOf = (state: AccessState): string | null =>
  state.engagement ?? (state.engagements.length === 1 ? (state.engagements[0] ?? null) : null)

/** Every role the caller holds that reaches the page's engagement: given on it, on one of its spaces,
 *  or in every engagement. */
export const grantsHere = (state: AccessState): readonly Grant[] => {
  const here = engagementOf(state)
  const held = [...(state.grants?.direct ?? []), ...(state.grants?.through_groups ?? [])]
  return held.filter((grant) => grant.engagement === null || grant.engagement === here)
}

const capitalised = (word: string): string => word.charAt(0).toUpperCase() + word.slice(1)

/** A role as people read it: `writer` is *Writer*, `system-administrator` *System administrator*. */
export const roleName = (role: string): string => capitalised(role.replace(/[-_]/g, ' '))

/** Where a role holds, in words, or null where it is the page's whole engagement. */
export const grantPlace = (grant: Grant): string | null => {
  if (grant.engagement === null) return grant.space === null ? EVERY_ENGAGEMENT : `${grant.space} ${EVERY_ENGAGEMENT}`
  return grant.space
}

/**
 * The scope a role given with no engagement holds on, as a person reads it: the same role in every
 * engagement, those added later included. It is not system administration.
 */
export const EVERY_ENGAGEMENT = 'in every engagement'

/** Where a role holds, with its preposition: *in every engagement*, *on ENG*, *on the space S in ENG*. */
export const placePhrase = (engagement: string | null, space: string | null): string => {
  if (engagement === null) return space === null ? EVERY_ENGAGEMENT : `on the space ${space} ${EVERY_ENGAGEMENT}`
  return space === null ? `on ${engagement}` : `on the space ${space} in ${engagement}`
}

/** One role the account control lists: its name and, where it is narrower or wider, its place. */
export interface RoleHere {
  readonly key: string
  readonly role: string
  readonly place: string | null
}

const keyOf = (grant: Grant): string =>
  `${grant.role}|${grant.engagement ?? ''}|${grant.space ?? ''}`

/** The caller's roles here, each once, a system administrator's standing first. */
export const rolesHere = (state: AccessState): readonly RoleHere[] => {
  const seen = new Map<string, RoleHere>()
  for (const grant of grantsHere(state)) {
    const key = keyOf(grant)
    if (!seen.has(key)) seen.set(key, { key, role: roleName(grant.role), place: grantPlace(grant) })
  }
  const standing: readonly RoleHere[] = state.principal?.system_administrator === true
    ? [{ key: 'system-administrator', role: 'System administrator', place: null }]
    : []
  return [...standing, ...seen.values()]
}

/**
 * What the caller administers. A system administrator administers the deployment; an `admin` role on
 * the page's engagement as a whole, or in every engagement, administers that engagement. An `admin` role
 * on one space alone administers only that space, which no page of the administration area addresses
 * by itself, so it opens none of them.
 */
export const administrationScope = (state: AccessState | null): AdministrationScope | null => {
  if (state === null || state.mode === 'none' || !state.authenticated) return null
  if (state.principal?.system_administrator === true) return { kind: 'deployment' }
  const engagement = engagementOf(state)
  if (engagement === null) return null
  const administers = grantsHere(state).some((grant) => grant.role === ADMIN_ROLE && grant.space === null)
  return administers ? { kind: 'engagement', engagement } : null
}

/** How a scope is named beside the *Administration* entry. */
export const scopeLabel = (scope: AdministrationScope): string =>
  scope.kind === 'deployment' ? 'deployment' : scope.engagement

/** Initials for an avatar: the first letters of the first two words of a name, or of a login. */
export const initialsOf = (name: string): string => {
  const words = name.split(/[\s.@_-]+/).filter((word) => word.length > 0)
  return words.slice(0, 2).map((word) => word.charAt(0).toUpperCase()).join('') || '?'
}

/**
 * Whether a system administrator counts as active (Q28): enabled and not past its end. Whether it can
 * sign in under the deployment's sign-in mode is the server's to judge; the server refuses removing the
 * last active one either way.
 */
export const activeAdministrator = (
  account: { readonly system_administrator: boolean, readonly state: string, readonly expires_at: number | null },
  now: number,
): boolean => account.system_administrator && account.state === 'active'
  && (account.expires_at === null || account.expires_at > now)
