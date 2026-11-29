import { describe, expect, it } from 'vitest'
import { accessGrid, cellWords, placeName } from './accessGrid'

const cell = (repository: string, space: string | null, kind: string, read: boolean, write: boolean, type = '') =>
  ({ repository, space, kind, type, read, write })

describe('the access grid', () => {
  it('orders the engagement, its spaces by name, then the enterprise baseline, and ignores type-level cells', () => {
    const grid = accessGrid([
      cell('enterprise', null, 'entity', true, false),
      cell('ENG', 'zeta', 'entity', true, true),
      cell('ENG', null, 'entity', true, false),
      cell('ENG', 'alpha', 'entity', false, false),
      cell('ENG', null, 'diagram', true, false),
      cell('ENG', null, 'entity', true, true, 'application-component'),
    ])

    expect(grid.places.map(placeName)).toEqual(['ENG, not in a space', 'Space: alpha', 'Space: zeta', 'Enterprise baseline'])
    expect(grid.kinds).toEqual(['entity', 'diagram'])
    expect(accessGrid([cell('E', null, 'scratchpad', true, true), cell('E', null, 'entity', true, true)]).kinds)
      .toEqual(['entity', 'scratchpad'])
    const words = (row: number) => {
      const place = grid.places[row]
      return cellWords(place === undefined ? undefined : grid.at(place, 'entity'))
    }
    expect([words(0), words(1), words(2)]).toEqual(['read', '—', 'read · write'])
  })
})
