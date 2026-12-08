/**
 * Several elements deleted from the model at once, in the order Save can delete them (B201): each after the
 * selected elements relating to it, whose relations go with them; what still holds one is named.
 */
import { describe, expect, it } from 'vitest'
import { deletionPlan } from '../canvasDeletion'

const rel = (source: string, target: string) => ({ source, target })

describe('a deletion of several elements', () => {
  it('deletes a source before what it relates to, so the relation goes with it and holds nothing', () => {
    const plan = deletionPlan(['B', 'A'], [rel('A', 'B')])
    expect(plan.order).toEqual(['A', 'B'])
    expect(plan.going('A')).toEqual([rel('A', 'B')])
    expect(plan.holding('B')).toEqual([])
  })

  it('names a relation into one from outside the selection as holding it', () => {
    const plan = deletionPlan(['A', 'B'], [rel('X', 'B'), rel('A', 'B')])
    expect(plan.holding('B')).toEqual([rel('X', 'B')])
  })

  it('names what a cycle leaves holding the one deleted first', () => {
    const plan = deletionPlan(['A', 'B'], [rel('A', 'B'), rel('B', 'A')])
    expect(plan.order).toEqual(['A', 'B'])
    expect(plan.holding('A')).toEqual([rel('B', 'A')])
    expect(plan.holding('B')).toEqual([])
  })

  it('is one element as it always was: its own relations go, those into it hold it', () => {
    const plan = deletionPlan(['A'], [rel('A', 'B'), rel('C', 'A'), rel('A', 'A')])
    expect(plan.going('A')).toEqual([rel('A', 'B'), rel('A', 'A')])
    expect(plan.holding('A')).toEqual([rel('C', 'A')])
  })
})
