import type { AccessState } from './schemas/access'
import type { components } from './schemas/openapi.generated'
import { administrationScope, engagementOf } from './accessRoles'
import { ENTERPRISE_REPOSITORY } from './accessGrid'
import { dayToSeconds } from './posixTime'

/**
 * Where an administrator may give a role from this page: the engagement as a whole, each of its spaces,
 * and — for a system administrator — the whole deployment. The spaces are those the caller's scope mask
 * names for this engagement. The server decides each assignment again; this offers only what it names.
 */

type AssignRole = components['schemas']['AssignRole']

export interface RolePlace {
  readonly key: string
  readonly label: string
  readonly on: AssignRole['on']
  readonly space: string | null
}

export const rolePlaces = (state: AccessState | null): readonly RolePlace[] => {
  const scope = administrationScope(state)
  const engagement = state === null ? null : engagementOf(state)
  if (scope === null || engagement === null || state === null) return []
  const spaces = [...new Set((state.mask?.cells ?? [])
    .filter((cell) => cell.repository !== ENTERPRISE_REPOSITORY && cell.space !== null)
    .map((cell) => cell.space ?? ''))].sort()
  return [
    { key: 'engagement', label: `All of ${engagement}`, on: 'engagement', space: null },
    ...spaces.map((space) => ({
      key: `space:${space}`, label: `${space} in ${engagement}`, on: 'engagement' as const, space,
    })),
    ...(scope.kind === 'deployment'
      ? [{ key: 'deployment', label: 'Whole deployment', on: 'deployment' as const, space: null }]
      : []),
  ]
}

/** One row of a "give roles" form: a role, a place, and an optional last day. */
export interface RoleRow {
  role: string
  place: string
  until: string
}

export const emptyRoleRow = (places: readonly RolePlace[]): RoleRow =>
  ({ role: 'reader', place: places[0]?.key ?? '', until: '' })

/** The batch change that gives `row` to the subject; null for a row naming no place offered. */
export const assignmentOf = (
  subject: { readonly kind: 'account' | 'group', readonly id: string }, row: RoleRow, places: readonly RolePlace[],
): AssignRole | null => {
  const place = places.find((candidate) => candidate.key === row.place)
  if (place === undefined || row.role === '') return null
  return {
    kind: 'assign_role', on: place.on, space: place.space, role: row.role,
    subject_kind: subject.kind, subject_id: subject.id, expires_at: row.until === '' ? null : dayToSeconds(row.until),
  }
}

type RemoveRole = components['schemas']['RemoveRole']
type Grant = { readonly subject_kind: 'account' | 'group', readonly subject_id: string, readonly role: string,
  readonly engagement: string | null, readonly space: string | null, readonly expires_at: number | null }

/** The batch change that takes `grant` away from this engagement's page; null for a role of another engagement. */
export const removalOf = (grant: Grant, here: string | null): RemoveRole | null => {
  if (grant.engagement !== null && grant.engagement !== here) return null
  return {
    kind: 'remove_role', on: grant.engagement === null ? 'deployment' : 'engagement', space: grant.space,
    role: grant.role, subject_kind: grant.subject_kind, subject_id: grant.subject_id,
  }
}

/** The change that gives `grant` back, as *Undo* posts it. */
export const restorationOf = (removal: RemoveRole, expiresAt: number | null): AssignRole =>
  ({ ...removal, kind: 'assign_role', expires_at: expiresAt })
