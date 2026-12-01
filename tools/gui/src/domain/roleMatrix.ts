import type { Assignment } from './schemas/accessAdministration'
import { endsWithin } from './posixTime'
import { SYSTEM_ADMINISTRATOR_ROLE } from './accessRoles'

/**
 * Who holds which roles where in one engagement, as a matrix: one row per account or group holding a
 * role here, one column for the engagement as a whole and one per space, and in each cell every role the
 * row's subject holds there. A role given on the whole deployment shows in the engagement's column; one
 * given on a whole space, for every engagement, shows in that space's column. Each is marked so.
 */

export interface MatrixColumn {
  readonly key: string
  /** Null for the engagement as a whole. */
  readonly space: string | null
  /** Present on columns of detached engagements. */
  readonly detachedEngagement?: string
}

export interface MatrixRow {
  readonly key: string
  readonly subjectKind: Assignment['subject_kind']
  readonly subjectId: string
}

/** How wide a held role reaches beyond the cell it is drawn in. */
export type Breadth = 'here' | 'whole deployment' | 'all engagements'

export interface MatrixRole {
  readonly assignment: Assignment
  readonly breadth: Breadth
}

export interface RoleMatrix {
  readonly columns: readonly MatrixColumn[]
  readonly rows: readonly MatrixRow[]
  readonly cell: (row: MatrixRow, column: MatrixColumn) => readonly MatrixRole[]
}

const breadthOf = (assignment: Assignment): Breadth => {
  if (assignment.engagement !== null) return 'here'
  return assignment.space === null ? 'whole deployment' : 'all engagements'
}

const columnKey = (space: string | null): string => (space === null ? 'engagement' : `space:${space}`)

const reaches = (assignment: Assignment, here: string): boolean =>
  assignment.engagement === null || assignment.engagement === here

export interface MatrixFilter {
  /** Only rows whose subject's name contains this, as `nameOf` names it. */
  readonly text?: string
  readonly role?: string
  readonly space?: string | null
  readonly column?: string
  /** Only roles that end within the window, from `now`. */
  readonly endingWithin?: { readonly now: number, readonly days: number }
}

const kept = (assignment: Assignment, filter: MatrixFilter): boolean =>
  (filter.role === undefined || assignment.role === filter.role)
  && (filter.space === undefined || assignment.space === filter.space)
  && (filter.endingWithin === undefined
    || endsWithin(assignment.expires_at, filter.endingWithin.now, filter.endingWithin.days))

const assignmentColumn = (assignment: Assignment): string =>
  assignment.deactivated === null
    ? columnKey(assignment.space)
    : JSON.stringify([assignment.deactivated.engagement, assignment.space])

const project = (
  assignments: readonly Assignment[], columns: readonly MatrixColumn[], filter: MatrixFilter,
  nameOf: (id: string) => string,
): RoleMatrix => {
  const relevant = assignments
    .filter((assignment) => assignment.role !== SYSTEM_ADMINISTRATOR_ROLE && kept(assignment, filter))
    .filter((assignment) => filter.column === undefined || assignmentColumn(assignment) === filter.column)
    .filter((assignment) =>
      !filter.text || nameOf(assignment.subject_id).toLowerCase().includes(filter.text.toLowerCase()))
  const rows = new Map<string, MatrixRow>()
  for (const assignment of relevant) {
    const key = `${assignment.subject_kind}:${assignment.subject_id}`
    if (!rows.has(key)) rows.set(key, { key, subjectKind: assignment.subject_kind, subjectId: assignment.subject_id })
  }
  const ordered = [...rows.values()].sort((a, b) =>
    a.subjectKind.localeCompare(b.subjectKind) * -1 || nameOf(a.subjectId).localeCompare(nameOf(b.subjectId)))
  const cell = (row: MatrixRow, column: MatrixColumn): readonly MatrixRole[] => relevant
    .filter((assignment) => assignment.subject_kind === row.subjectKind && assignment.subject_id === row.subjectId)
    .filter((assignment) => assignmentColumn(assignment) === column.key)
    .map((assignment) => ({ assignment, breadth: breadthOf(assignment) }))
  return { columns, rows: ordered, cell }
}

const currentColumns = (spaces: readonly string[]): MatrixColumn[] =>
  [null, ...spaces].map((space) => ({ key: columnKey(space), space }))

export const roleMatrix = (
  assignments: readonly Assignment[], spaces: readonly string[], here: string,
  filter: MatrixFilter = {}, nameOf: (id: string) => string = (id) => id,
): RoleMatrix => project(
  assignments.filter((assignment) => assignment.deactivated === null && reaches(assignment, here)),
  currentColumns(spaces), filter, nameOf,
)

/** The administration display includes historical assignments in columns for the places that were detached. */
export const assignmentMatrix = (
  assignments: readonly Assignment[], spaces: readonly string[], here: string,
  filter: MatrixFilter = {}, nameOf: (id: string) => string = (id) => id,
): RoleMatrix => {
  const detached = new Map<string, MatrixColumn>()
  for (const assignment of assignments) {
    const engagement = assignment.deactivated?.engagement
    if (engagement === undefined) continue
    const key = assignmentColumn(assignment)
    detached.set(key, { key, space: assignment.space, detachedEngagement: engagement })
  }
  return project(
    assignments.filter((assignment) => assignment.deactivated !== null || reaches(assignment, here)),
    [...currentColumns(spaces), ...[...detached.values()].sort((a, b) => a.key.localeCompare(b.key))], filter, nameOf,
  )
}
