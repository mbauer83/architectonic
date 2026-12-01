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
}

export interface MatrixRow {
  readonly key: string
  readonly subjectKind: Assignment['subject_kind']
  readonly subjectId: string
}

/** How wide a held role reaches beyond the cell it is drawn in. */
export type Breadth = 'here' | 'whole deployment' | 'all engagements'

export interface HeldRole {
  readonly assignment: Assignment
  readonly breadth: Breadth
}

export interface RoleMatrix {
  readonly columns: readonly MatrixColumn[]
  readonly rows: readonly MatrixRow[]
  readonly cell: (row: MatrixRow, column: MatrixColumn) => readonly HeldRole[]
}

const breadthOf = (assignment: Assignment): Breadth => {
  if (assignment.engagement !== null) return 'here'
  return assignment.space === null ? 'whole deployment' : 'all engagements'
}

const columnKey = (space: string | null): string => (space === null ? 'engagement' : `space:${space}`)

/** The active assignments that reach `here`: given on it, on one of its spaces, on a whole space, or everywhere —
 *  but not a system administrator's standing, which is named above the matrix and managed on Deployment. */
const reaching = (assignments: readonly Assignment[], here: string): readonly Assignment[] =>
  assignments.filter((assignment) => assignment.deactivated === null
    && (assignment.engagement === null || assignment.engagement === here)
    && assignment.role !== SYSTEM_ADMINISTRATOR_ROLE)

export interface MatrixFilter {
  /** Only rows whose subject's name contains this, as `nameOf` names it. */
  readonly text?: string
  readonly role?: string
  readonly space?: string | null
  /** Only roles that end within the window, from `now`. */
  readonly endingWithin?: { readonly now: number, readonly days: number }
}

const kept = (assignment: Assignment, filter: MatrixFilter): boolean =>
  (filter.role === undefined || assignment.role === filter.role)
  && (filter.space === undefined || assignment.space === filter.space)
  && (filter.endingWithin === undefined
    || endsWithin(assignment.expires_at, filter.endingWithin.now, filter.endingWithin.days))

export const roleMatrix = (
  assignments: readonly Assignment[], spaces: readonly string[], here: string,
  filter: MatrixFilter = {}, nameOf: (id: string) => string = (id) => id,
): RoleMatrix => {
  const relevant = reaching(assignments, here)
    .filter((assignment) => kept(assignment, filter))
    .filter((assignment) =>
      !filter.text || nameOf(assignment.subject_id).toLowerCase().includes(filter.text.toLowerCase()))
  const columns: MatrixColumn[] = [null, ...spaces].map((space) => ({ key: columnKey(space), space }))
  const rows = new Map<string, MatrixRow>()
  for (const assignment of relevant) {
    const key = `${assignment.subject_kind}:${assignment.subject_id}`
    if (!rows.has(key)) rows.set(key, { key, subjectKind: assignment.subject_kind, subjectId: assignment.subject_id })
  }
  const ordered = [...rows.values()].sort((a, b) =>
    a.subjectKind.localeCompare(b.subjectKind) * -1 || nameOf(a.subjectId).localeCompare(nameOf(b.subjectId)))
  const cell = (row: MatrixRow, column: MatrixColumn): readonly HeldRole[] => relevant
    .filter((assignment) => assignment.subject_kind === row.subjectKind && assignment.subject_id === row.subjectId)
    .filter((assignment) => assignment.space === column.space)
    .map((assignment) => ({ assignment, breadth: breadthOf(assignment) }))
  return { columns, rows: ordered, cell }
}
