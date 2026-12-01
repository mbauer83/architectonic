import { describe, expect, it } from 'vitest'
import { assignmentMatrix, breadthWords, roleMatrix } from './roleMatrix'

const assignment = (subject_id: string, role: string, engagement: string | null, space: string | null = null,
  subject_kind: 'account' | 'group' = 'account', expires_at: number | null = null) =>
  ({ id: `${subject_id}-${role}-${space ?? ''}`, subject_kind, subject_id, role, engagement, space, expires_at, deactivated: null })

describe('the role matrix of an engagement', () => {
  const assignments = [
    assignment('tom', 'reader', 'ENG'),
    assignment('tom', 'writer', 'ENG', 'storefront', 'account', 500),
    assignment('tom', 'reviewer', 'ENG', 'storefront'),
    assignment('arch', 'writer', 'ENG', null, 'group'),
    assignment('aud', 'reader', null, null, 'group'),
    assignment('jonas', 'admin', null, 'storefront'),
    assignment('other', 'admin', 'OTHER'),
    assignment('ada', 'system-administrator', null),
  ]

  it('has a row per subject holding a role here, groups first, and a column for the engagement and each space', () => {
    const matrix = roleMatrix(assignments, ['storefront'], 'ENG')

    expect(matrix.columns.map((column) => column.key)).toEqual(['engagement', 'space:storefront'])
    expect(matrix.rows.map((row) => row.subjectId)).toEqual(['arch', 'aud', 'jonas', 'tom'])
  })

  it('shows every role a subject holds in a cell, marking those that reach wider', () => {
    const matrix = roleMatrix(assignments, ['storefront'], 'ENG')
    const [whole, storefront] = matrix.columns
    const row = (id: string) => matrix.rows.find((candidate) => candidate.subjectId === id)
    const cell = (id: string, column: typeof whole) => {
      const found = row(id)
      return found === undefined || column === undefined ? [] : matrix.cell(found, column).map((held) => [held.assignment.role, held.breadth])
    }

    expect(cell('tom', storefront)).toEqual([['writer', 'here'], ['reviewer', 'here']])
    expect(cell('aud', whole)).toEqual([['reader', 'every-engagement']])
    expect(cell('jonas', storefront)).toEqual([['admin', 'every-engagement']])
    expect(breadthWords('every-engagement')).toBe('in every engagement')
    expect(breadthWords('here')).toBe('')
  })

  it('excludes deactivated assignments from held roles and subject rows', () => {
    const active = assignment('tom', 'reader', 'ENG')
    const deactivated = { engagement: 'ENG', since: 500 }
    const matrix = roleMatrix([
      active,
      { ...assignment('tom', 'writer', 'ENG'), deactivated },
      { ...assignment('arch', 'writer', 'ENG', null, 'group'), deactivated },
    ], [], 'ENG')

    expect(matrix.rows.map((row) => row.subjectId)).toEqual(['tom'])
    expect(matrix.rows.flatMap((row) => matrix.columns.flatMap((column) => matrix.cell(row, column))))
      .toEqual([{ assignment: active, breadth: 'here' }])
  })

  it('narrows to a role, a place, a name, or what ends within the window', () => {
    expect(roleMatrix(assignments, ['storefront'], 'ENG', { role: 'admin' }).rows.map((row) => row.subjectId)).toEqual(['jonas'])
    expect(roleMatrix(assignments, ['storefront'], 'ENG', { endingWithin: { now: 0, days: 1 } }).rows.map((row) => row.subjectId)).toEqual(['tom'])
    expect(roleMatrix(assignments, ['storefront'], 'ENG', { text: 'AR' }).rows.map((row) => row.subjectId)).toEqual(['arch'])
  })

  it('lists assignments in the detached engagement column even if the current engagement has the same space', () => {
    const active = assignment('tom', 'reader', 'ENG', 'storefront')
    const detached = {
      ...assignment('arch', 'writer', 'CLOSED', 'storefront', 'group'),
      deactivated: { engagement: 'CLOSED', since: 500 },
    }
    const matrix = assignmentMatrix([active, detached], ['storefront'], 'ENG')
    const row = matrix.rows.find((candidate) => candidate.subjectId === 'arch')!
    const currentColumn = matrix.columns.find((column) => column.key === 'space:storefront')!
    const detachedColumn = matrix.columns.find((column) => column.detachedEngagement === 'CLOSED')!

    expect(detachedColumn.space).toBe('storefront')
    expect(matrix.cell(row, currentColumn)).toEqual([])
    expect(matrix.cell(row, detachedColumn)).toEqual([{ assignment: detached, breadth: 'here' }])
    expect(assignmentMatrix([active, detached], ['storefront'], 'ENG', { column: detachedColumn.key })
      .rows.map((candidate) => candidate.subjectId)).toEqual(['arch'])
  })
})
