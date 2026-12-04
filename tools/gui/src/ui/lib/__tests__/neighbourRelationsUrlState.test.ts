import { describe, expect, it } from 'vitest'
import type { LocationQuery } from 'vue-router'
import { neighbourRelationsShown, withNeighbourRelations } from '../neighbourRelationsUrlState'

describe('the neighbour-relations switch is part of the view\'s address', () => {
  it('round-trips both positions of the switch', () => {
    for (const shown of [true, false]) {
      expect(neighbourRelationsShown(withNeighbourRelations({}, shown) as LocationQuery)).toBe(shown)
    }
  })

  it('says nothing for the default, and removes what an earlier choice wrote', () => {
    expect(withNeighbourRelations({ viewpoint: 'v1' }, false)).toEqual({ viewpoint: 'v1' })
    expect(withNeighbourRelations({ neighbours: 'shown', hide: 'domain:motivation' }, false))
      .toEqual({ hide: 'domain:motivation' })
  })

  it('keeps the keys the explorer already carries', () => {
    expect(withNeighbourRelations({ hide: 'domain:motivation', 'param.depth': '2' }, true))
      .toEqual({ hide: 'domain:motivation', 'param.depth': '2', neighbours: 'shown' })
  })

  it('reads anything but its own word as the default', () => {
    for (const query of [{}, { neighbours: '' }, { neighbours: 'yes' }, { neighbours: ['shown', 'shown'] }]) {
      expect(neighbourRelationsShown(query as LocationQuery)).toBe(false)
    }
  })
})
