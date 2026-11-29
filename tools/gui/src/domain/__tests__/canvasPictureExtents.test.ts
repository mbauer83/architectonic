/**
 * A picture's box and the extent it spans are one shape said two ways: the readers speak in boxes, the layout rules
 * (a breach's areas, a line's ports, a card's corners) in extents. One conversion each way serves every canvas.
 */
import { describe, expect, it } from 'vitest'
import { boxOfExtent, extentOfBox } from '../canvasPicture'
import { breachBoxes } from '../layout/sessionBreaches'

describe('a box and its extent', () => {
  it('spans the same rectangle either way', () => {
    const box = { x: 10, y: 20, width: 30, height: 40 }

    expect(extentOfBox(box)).toEqual({ left: 10, top: 20, right: 40, bottom: 60 })
    expect(boxOfExtent(extentOfBox(box))).toEqual(box)
  })

  it('marks a breach area no record draws in the box the extent spans', () => {
    const breach = { defect: 'obscured', nodes: [], areas: [{ left: 5, top: 6, right: 15, bottom: 26 }] }

    expect(breachBoxes([breach], { places: [], points: [] })).toEqual([{ x: 5, y: 6, width: 10, height: 20 }])
  })
})
