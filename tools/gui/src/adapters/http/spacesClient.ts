import { SpaceSchema } from '../../domain/schemas/engagements'
import type { Space, SpaceMember } from '../../domain/schemas/engagements'
import { GroupListSchema } from '../../domain/schemas/groups'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import { decoded, everyItem, request } from './accessClient'
import { engagementBase } from './apiAddress'
import { buildUrl } from './httpTransport'

/**
 * Spaces over HTTP (`/admin/api/spaces`): content groups of the deployment's engagements that roles are
 * given on as one place. System administrators make them; a content group is in one space at most, and
 * adding it to a second is refused, naming the space that holds it.
 */

const spaces = (path = ''): string => buildUrl(`/spaces${path}`, undefined, true)

export const listSpaces = (): Promise<readonly Space[]> => everyItem(spaces(), SpaceSchema)

export const createSpace = async (name: string, description: string): Promise<Space> =>
  decoded(await request(spaces(), 'POST', { name, description, members: [] }), SpaceSchema)

/** Replace what the space holds; refused whole where a group is already in another space. */
export const replaceSpaceMembers = async (id: string, members: readonly SpaceMember[]): Promise<Space> =>
  decoded(await request(spaces(`/${encodeIdentitySegment(id)}`), 'PATCH', { members }), SpaceSchema)

export const deleteSpace = async (id: string): Promise<void> => {
  await request(spaces(`/${encodeIdentitySegment(id)}`), 'DELETE')
}

/** A content group an engagement offers: what kind of artifact it files, its slug, and its name. */
export interface ContentGroup {
  readonly kind: 'entity' | 'diagram' | 'document'
  readonly group: string
  readonly name: string
}

const AXES = [
  ['model-projects', 'entity'], ['diagram-collections', 'diagram'], ['document-collections', 'document'],
] as const

/** The content groups of the engagement called `engagement`, read at that engagement's own address. */
export const contentGroupsOf = async (engagement: string): Promise<readonly ContentGroup[]> => {
  const address = new URL(`${engagementBase(engagement)}/api/groups`, window.location.origin).toString()
  const groups = await decoded(await request(address, 'GET'), GroupListSchema)
  return AXES.flatMap(([axis, kind]) => (groups[axis] ?? [])
    .filter((entry) => !entry.archived)
    .map((entry) => ({ kind, group: entry.slug, name: entry.name })))
}
