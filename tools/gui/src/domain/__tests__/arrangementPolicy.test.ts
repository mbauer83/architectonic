/** Layout controls only where layout is possible (owner 2026-11-27): the canvas asks the declared arrangement. */
import { describe, expect, it } from 'vitest'
import { arrangementPolicy } from '../arrangementPolicy'

describe('what an arrangement lets the canvas do', () => {
  it('moves shapes freely and shows the layout controls on a free arrangement, or on none declared', () => {
    expect(arrangementPolicy({ arrangement: 'free' })).toMatchObject({ movesFreely: true, showsLayoutControls: true })
    expect(arrangementPolicy(null)).toMatchObject({ kind: 'free', showsLayoutControls: true })
  })

  it('shows nothing about layout where order is the layout', () => {
    const ordinal = arrangementPolicy({ arrangement: 'ordinal', axes: { x: 'lifeline', y: 'message' } })
    const banded = arrangementPolicy({ arrangement: 'banded-flow', band: 'swimlane' })

    expect(ordinal).toEqual({
      kind: 'ordinal', movesFreely: false, showsLayoutControls: false, axes: { x: 'lifeline', y: 'message' },
      pointsFillTheirPlace: true,
    })
    expect(banded).toMatchObject({ kind: 'banded-flow', showsLayoutControls: false, axes: { x: 'swimlane' } })
  })

  it('lets a band mean itself away from its flows, where a stem or a card means its nearest point', () => {
    expect(arrangementPolicy({ arrangement: 'banded-flow', band: 'swimlane' }).pointsFillTheirPlace).toBe(false)
    expect(arrangementPolicy({ arrangement: 'ordinal', axes: { x: 'lifeline' } }).pointsFillTheirPlace).toBe(true)
    expect(arrangementPolicy({ arrangement: 'free' }).pointsFillTheirPlace).toBe(true)
  })
})
