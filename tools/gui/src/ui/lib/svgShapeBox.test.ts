// @vitest-environment jsdom
//
// The box a picture's shape is drawn in, read from its own attributes: the one reading the sequence, activity and
// data-type canvases locate PlantUML's shapes by, so a shape any of them reads is read the same by the others.
import { describe, expect, it } from 'vitest'
import { shapeBoxOf } from './svgShapeBox'

const shape = (markup: string): Element => {
  const found = new DOMParser().parseFromString(`<svg xmlns="http://www.w3.org/2000/svg">${markup}</svg>`,
    'image/svg+xml').documentElement.firstElementChild
  if (!found) throw new Error('no shape')
  return found
}

describe('the box a shape is drawn in', () => {
  it.each([
    ['a rectangle', '<rect x="10" y="20" width="30" height="40"/>', { x: 10, y: 20, width: 30, height: 40 }],
    ['an ellipse', '<ellipse cx="50" cy="60" rx="10" ry="5"/>', { x: 40, y: 55, width: 20, height: 10 }],
    ['a line drawn right to left', '<line x1="30" y1="5" x2="10" y2="5"/>', { x: 10, y: 5, width: 20, height: 0 }],
    ['a polygon', '<polygon points="10,20 30,40 50,20 30,0"/>', { x: 10, y: 0, width: 40, height: 40 }],
    ['a line of text, up from its baseline', '<text x="5" y="30" font-size="12" textLength="40">Act</text>',
      { x: 5, y: 18, width: 40, height: 15 }],
  ])('reads %s', (_name, markup, box) => {
    expect(shapeBoxOf(shape(markup))).toEqual(box)
  })

  it('reads no box for a shape it does not know', () => {
    expect(shapeBoxOf(shape('<path d="M0,0 L10,10"/>'))).toBeNull()
  })
})
