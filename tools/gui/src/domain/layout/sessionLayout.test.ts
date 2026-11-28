/**
 * A structure session's layout steps folded into what the server draws and Save stores (DT-28): placements
 * accumulate, a later one wins, *automatic* sets everything before it aside.
 */
import { describe, expect, it } from 'vitest'
import { changesLayout, layoutPatchOf, placedFrom, sessionLayout } from './sessionLayout'

describe('a session’s layout', () => {
  it('is nothing until something is placed', () => {
    const none = sessionLayout([undefined, undefined])
    expect(changesLayout(none)).toBe(false)
    expect(layoutPatchOf(none)).toEqual({})
  })

  it('keeps the last placement of each shape', () => {
    const layout = sessionLayout([
      { kind: 'place', elements: { a: { x: 1, y: 2 } } },
      undefined,
      { kind: 'place', elements: { a: { x: 5, y: 6 }, b: { x: 0, y: 0 } } },
    ])
    expect(layoutPatchOf(layout)).toEqual({ elements: { a: { value: { x: 5, y: 6 } }, b: { value: { x: 0, y: 0 } } } })
  })

  it('starts again from automatic layout', () => {
    const layout = sessionLayout([
      { kind: 'place', elements: { a: { x: 1, y: 2 } } },
      { kind: 'automatic' },
      { kind: 'place', elements: { b: { x: 3, y: 4 } } },
    ])
    expect(layout).toEqual({ automatic: true, elements: { b: { x: 3, y: 4 } }, relations: {} })
    expect(changesLayout(sessionLayout([{ kind: 'automatic' }]))).toBe(true)
  })

  it('states the last route of each line beside the placements', () => {
    const layout = sessionLayout([
      { kind: 'place', elements: {}, relations: { t1: { label: { at: 0.5, dx: 0, dy: -10 } } } },
      { kind: 'place', elements: { a: { x: 1, y: 2 } }, relations: { t1: { to_text: { dx: 4, dy: 4 } } } },
    ])

    expect(changesLayout(layout)).toBe(true)
    expect(layoutPatchOf(layout)).toEqual({ elements: { a: { value: { x: 1, y: 2 } } },
      relations: { t1: { value: { to_text: { dx: 4, dy: 4 } } } } })
  })

  it('places a shape by its travel, in whole picture units', () => {
    expect(placedFrom({ x: 10.4, y: 20.6 }, 5.2, -0.4)).toEqual({ x: 16, y: 20 })
  })
})
