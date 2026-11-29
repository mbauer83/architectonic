// @vitest-environment jsdom
//
// What a step leaves selected: a node, a relation and a part inside a node stay selected while they are still in the
// content — a relation used to leave the selection on every redraw, so its Properties panel closed after each edit of
// one of its ends — and go with what took them away. `Shift`+click picks parts of one node together (DT-16).
import { describe, expect, it } from 'vitest'
import { nextTick, shallowRef } from 'vue'
import type { StructureContent } from '../../../domain/structureOffers'
import type { CanvasSession, StructureCanvas } from '../../lib/structureCanvases'
import { opensSelectionMenu, useStructureSelection } from '../useStructureSelection'

const canvas = {
  inside: (node: string) => (node === 'a' ? [{ id: 'a::1', says: '' }, { id: 'a::2', says: '' }]
    : node === 'b' ? [{ id: 'b::1', says: '' }] : []),
  outside: (id: string) => (id.includes('::') ? id.split('::')[0] : null),
} as unknown as StructureCanvas
const content = (links: readonly string[], nodes = ['a', 'b']): StructureContent => ({
  nodes: nodes.map((id) => ({ id, kind: 'k', fields: {} })),
  links: links.map((id) => ({ id, connection: 'c', source: 'a', target: 'b', fields: {} })),
})

const setup = () => {
  const now = shallowRef(content(['r']))
  const session = () => ({ content: now.value } as unknown as CanvasSession)
  return { now, selection: useStructureSelection({ canvas: () => canvas, session, reading: () => null }) }
}

describe('the selection across steps', () => {
  it('keeps a relation and a part selected while they are drawn, and lets them go with what took them', async () => {
    const { now, selection } = setup()
    selection.select('r')
    now.value = content(['r'])
    await nextTick()
    expect(selection.selected.value).toEqual(['r'])

    selection.select('a::2')
    now.value = content(['r'])
    await nextTick()
    expect(selection.selected.value).toEqual(['a::2'])
    now.value = content(['r'], ['b'])
    await nextTick()
    expect(selection.selected.value).toEqual([])
  })

  it('picks parts of one node together, and starts again on another node\'s', () => {
    const { selection } = setup()
    selection.select('a')
    selection.togglePart('a::1')
    selection.togglePart('a::2')
    expect(selection.selected.value).toEqual(['a::1', 'a::2'])
    selection.togglePart('a::1')
    expect(selection.selected.value).toEqual(['a::2'])
    selection.togglePart('b::1')
    expect(selection.selected.value).toEqual(['b::1'])
  })
})

describe('the menu a right-click opens on a selection of several shapes', () => {
  it('is the selection\'s, on one of the selected shapes or on a row inside one of them', () => {
    expect(opensSelectionMenu(['a', 'b'], [undefined, 'a'])).toBe(true)
    expect(opensSelectionMenu(['a', 'b'], ['a::row1', 'a'])).toBe(true)
  })

  it('is not the selection\'s off it, nor where only one shape is selected', () => {
    expect(opensSelectionMenu(['a', 'b'], ['c::row1', 'c'])).toBe(false)
    expect(opensSelectionMenu(['a'], [undefined, 'a'])).toBe(false)
  })
})
