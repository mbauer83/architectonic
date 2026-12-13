/**
 * What the editor writes is what the layout block reads: every route it can reach — bends and offsets from
 * PlantUML's fractional picture, from the pointer at any zoom — written with whole numbers and fractions only.
 *
 * `tests/fixtures/layout_geometry/written.json` holds the pairs; pytest holds the reader to accepting every
 * `written` and refusing every `reached`, and this file holds the writer to turning one into the other.
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import type { Extent } from '../geometry'
import type { Route } from '../orthogonal'
import type { LayoutGeometry } from '../../schemas/diagramLayoutGeometry'
import { layoutOf, writtenRoute } from '../arrangementLayout'
import { drawnArrangement, moved } from '../canvasArrangement'
import { LINE_DRAWING, SHAPE_DRAWING } from './canvasDrawingFixtures'

const FIXTURES = new URL('../../../../../../tests/fixtures/layout_geometry/', import.meta.url)
const { routes } = JSON.parse(readFileSync(fileURLToPath(new URL('written.json', FIXTURES)), 'utf-8')) as {
  routes: { name: string; reached: Route; written: Route }[]
}

describe('a route as the editor writes it', () => {
  it.each(routes)('$name', ({ reached, written }) => {
    expect(writtenRoute(reached)).toEqual(written)
  })
})

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })
const element = (alias: string, key: string, extent: Extent, inside?: string) => ({
  alias, key, label: alias, extent, inside, words: [], outside_label: undefined, drawing: SHAPE_DRAWING,
})

/** PlantUML's picture as it draws one: two connected elements in a box, every extent fractional. */
const picture: LayoutGeometry = {
  artifact_id: 'ARC@1.a.test',
  name: 'Test',
  canvas: at(0, 0, 800, 400),
  backdrop: [],
  surround: { drawn: { left: 0, top: 0, right: 0, bottom: 0 }, parts: [] },
  elements: [
    element('A', 'FNC@1.a', at(295.5, 233.2969, 486.4926, 284.9887), 'G'),
    element('B', 'FNC@2.b', at(546.5, 233.2969, 749.4457, 284.9887), 'G'),
  ],
  boxes: [{
    alias: 'G', kind: 'authored-grouping', section: 'boxes', key: 'g-1', label: 'Review',
    extent: at(279, 201.2969, 765, 301.2969), inside: undefined, words: [], title_band: at(480, 201.3, 560, 219.3),
    drawing: SHAPE_DRAWING,
  }],
  relations: [{
    index: 0, key: 'r', source: 'A', target: 'B', decorated: [false, true],
    course: [[486.7, 268.2969], [540.2, 268.2969]], label: '', label_size: undefined, drawing: LINE_DRAWING,
  }],
}

/** Every number of *value* that is not whole, by where it is; a place along a side is a fraction and passes. */
const fractions = (value: unknown, where = ''): string[] => {
  if (typeof value === 'number') return Number.isInteger(value) ? [] : [`${where} = ${value}`]
  if (Array.isArray(value)) return value.flatMap((one, index) => fractions(one, `${where}[${index}]`))
  if (value && typeof value === 'object') {
    return Object.entries(value).flatMap(([key, one]) => (key === 'at' ? [] : fractions(one, `${where}.${key}`)))
  }
  return []
}

describe('an arrangement written down', () => {
  it('states whole numbers for a box and its line moved by a fraction, as a snap from a fractional edge moves them', () => {
    const route: Route = { from: { side: 'right', at: 0.5 }, to: { side: 'left', at: 0.7 }, via: [[516, 259], [516, 269]] }
    const stated = { ...drawnArrangement(picture), routes: new Map([['r', route]]) }
    const snapped = moved(picture, stated, 'G', 23.7, 41.3 - 0.2969)

    expect(fractions(layoutOf(picture, snapped))).toEqual([])
    expect(layoutOf(picture, snapped).relations?.r.via).toEqual([[540, 300], [540, 310]])
  })
})
