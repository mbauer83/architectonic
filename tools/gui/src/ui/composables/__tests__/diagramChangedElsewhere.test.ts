/**
 * Whether a diagram read again is the one a session read: by its revision, and by its layout whatever order
 * the two readings spell the layout's keys in — a layout patch and a read answer with the same block.
 */
import { describe, expect, it } from 'vitest'
import { sameStoredDiagram } from '../useDiagramChangedElsewhere'

describe('two readings of a stored diagram', () => {
  const layout = { elements: { A: { x: 10, y: 20 }, B: { x: 30, y: 40, w: 100 } }, z: ['A', 'B'] }

  it('are of one state when the layout differs only in the order of its keys', () => {
    const respelled = { z: ['A', 'B'], elements: { B: { w: 100, y: 40, x: 30 }, A: { y: 20, x: 10 } } }
    expect(sameStoredDiagram({ revision: 'r1', layout }, { revision: 'r1', layout: respelled })).toBe(true)
  })

  it('are of one state when neither states a layout, however that is said', () => {
    expect(sameStoredDiagram({ revision: 'r1', layout: null }, { revision: 'r1' })).toBe(true)
  })

  it('differ when what the diagram draws was replaced', () => {
    expect(sameStoredDiagram({ revision: 'r1', layout }, { revision: 'r2', layout })).toBe(false)
  })

  it('differ when only the layout moved, which the revision does not cover', () => {
    const moved = { ...layout, elements: { ...layout.elements, A: { x: 11, y: 20 } } }
    expect(sameStoredDiagram({ revision: 'r1', layout }, { revision: 'r1', layout: moved })).toBe(false)
    expect(sameStoredDiagram({ revision: 'r1', layout }, { revision: 'r1' })).toBe(false)
  })

  it('keep the order of a list, which is what a stacking order states', () => {
    expect(sameStoredDiagram({ revision: 'r1', layout }, { revision: 'r1', layout: { ...layout, z: ['B', 'A'] } })).toBe(false)
  })
})
