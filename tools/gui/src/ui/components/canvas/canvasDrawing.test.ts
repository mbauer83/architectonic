/**
 * Where the canvas takes a shape to drag it, where its handles sit, and how it marks a breach. The order it
 * paints in is `canvasPaintOrder.test.ts`.
 */
import { describe, expect, it } from 'vitest'
import type { Extent } from '../../../domain/layout/geometry'
import { routingBandOf } from '../../../domain/layout/canvasRouting'
import { SHAPE_DRAWING } from '../../../domain/layout/__tests__/canvasDrawingFixtures'
import { breachMarksOf, dragRegionOf, handlesOf, outlineOf, outlineOfShortBand, pointsAttribute } from './canvasDrawing'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })

const box = (alias: string, inside?: string) => ({
  alias, kind: 'domain' as const, section: 'boxes' as const, key: undefined, label: alias,
  extent: at(0, 0, 10, 10), inside, words: [], title_band: undefined, drawing: SHAPE_DRAWING,
})

describe('a grouping title band', () => {
  const titled = {
    ...box('G', undefined),
    extent: at(10, 10, 250, 90),
    words: [{ text: 'Group', x: 110, y: 25, width: 30 }],
    title_band: at(86, 10, 164, 28), drawing: SHAPE_DRAWING,
  }

  it('is a routing obstacle only as wide as its title', () => {
    expect(routingBandOf(titled, at(10, 40, 250, 120))).toEqual(at(86, 40, 164, 58))
  })

  it('is dragged by across the box full width', () => {
    const now = at(10, 40, 250, 120)
    const band = routingBandOf(titled, now) as Extent
    const region = dragRegionOf(now, 18)
    expect(region).toEqual(at(10, 40, 250, 58))
    expect(region.left).toBeLessThan(band.left)
    expect(region.right).toBeGreaterThan(band.right)
  })

  it('leaves an element its whole outline to drag by', () => {
    expect(dragRegionOf(at(0, 0, 40, 20))).toEqual(at(0, 0, 40, 20))
  })
})

describe('a breach mark', () => {
  const ends = [at(0, 0, 50, 20), at(100, 0, 150, 20)]
  const endsOf = () => ends

  it('traces a stretch that breaks a rule, and frames nothing', () => {
    const [mark] = breachMarksOf([{ relation: 0, rule: 'jog', tier: 'soft', at: [{ x: 10, y: 10 }, { x: 10, y: 50 }] }], endsOf)
    expect(mark.frames).toEqual([])
  })

  it('frames both ends of a breach of the whole relation', () => {
    const [mark] = breachMarksOf([{ relation: 0, rule: 'ends-overlap', tier: 'hard', at: [] }], endsOf)
    expect(mark.frames).toEqual(ends)
  })

  it('frames the area two boxes both cover, and no end of any line', () => {
    const area = at(40, 40, 60, 80)
    const [mark] = breachMarksOf(
      [{ relation: -1, rule: 'boxes-overlap', tier: 'soft', at: [], boxes: ['G1', 'DOM_application'], area }], endsOf,
    )
    expect(mark.frames).toEqual([area])
  })

  it('marks a breach found twice over the same stretch once', () => {
    const twice = [{ x: 0, y: 0 }, { x: 40, y: 0 }]
    const marks = breachMarksOf([
      { relation: 3, rule: 'text', tier: 'hard', at: twice },
      { relation: 3, rule: 'text', tier: 'hard', at: twice },
      { relation: 3, rule: 'jog', tier: 'soft', at: twice },
    ], endsOf)
    expect(marks.map((mark) => mark.breach.rule)).toEqual(['text', 'jog'])
  })
})

describe('the canvas drawing', () => {
  it('puts a handle on every corner and side', () => {
    const handles = handlesOf(at(0, 0, 100, 50))
    expect(handles.find((one) => one.handle === 'se')?.at).toEqual({ x: 100, y: 50 })
    expect(handles.find((one) => one.handle === 'n')?.at).toEqual({ x: 50, y: 0 })
    expect(handles).toHaveLength(8)
  })

  it('writes a course as SVG points', () => {
    expect(pointsAttribute([{ x: 1, y: 2 }, { x: 3, y: 4 }])).toBe('1,2 3,4')
  })
})

describe('a breach mark on screen at any zoom (owner walk 3, 10a)', () => {
  const box: Extent = { left: 100, top: 100, right: 220, bottom: 140 }

  it('stands three pixels off what it outlines where that is large enough to find', () => {
    expect(outlineOf(box, 1)).toEqual({ left: 97, top: 97, right: 223, bottom: 143 })
  })

  it('grows about its middle to 24 pixels either way when the zoom draws it smaller', () => {
    // At one picture unit to the tenth of a pixel the shape is 12 by 4 pixels; its outline is 24 by 24.
    const outline = outlineOf(box, 10)
    expect([outline.right - outline.left, outline.bottom - outline.top]).toEqual([240, 240])
    expect([(outline.left + outline.right) / 2, (outline.top + outline.bottom) / 2]).toEqual([160, 120])
  })

  it('outlines a band only where it is too short on screen to be found by itself', () => {
    const band = [{ x: 0, y: 50 }, { x: 40, y: 50 }]
    expect(outlineOfShortBand(band, 1)).toBeNull()
    expect(outlineOfShortBand(band, 4)).toEqual({ left: -28, top: 2, right: 68, bottom: 98 })
    expect(outlineOfShortBand([{ x: 0, y: 0 }], 4)).toBeNull()
  })
})
