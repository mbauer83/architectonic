/**
 * The box an SVG shape of a rendered picture is drawn in, read from its own attributes — no layout engine needed,
 * so a picture is read the same in the browser and under test. The structure canvases' picture readers (sequence,
 * activity, data-type) all locate what PlantUML drew this way; `svgExtent.ts` measures with the browser instead,
 * for pictures whose shapes it does not know.
 */
import type { PictureBox } from '../../domain/canvasPicture'

/** The size PlantUML sets text at where a text element states none. */
const TEXT_SIZE = 13

const numberOf = (element: Element, name: string): number => Number(element.getAttribute(name) ?? NaN)

const around = (xs: readonly number[], ys: readonly number[]): PictureBox | null => (xs.length
  ? { x: Math.min(...xs), y: Math.min(...ys), width: Math.max(...xs) - Math.min(...xs),
    height: Math.max(...ys) - Math.min(...ys) }
  : null)

/** The box `element` is drawn in — a rectangle, an ellipse, a line, a polygon or a line of text — or null for any
 * other shape. A text's box runs from its baseline up by its size, as wide as its stated length. */
export const shapeBoxOf = (element: Element): PictureBox | null => {
  switch (element.tagName.toLowerCase()) {
    case 'rect': return { x: numberOf(element, 'x'), y: numberOf(element, 'y'), width: numberOf(element, 'width'),
      height: numberOf(element, 'height') }
    case 'ellipse': return { x: numberOf(element, 'cx') - numberOf(element, 'rx'),
      y: numberOf(element, 'cy') - numberOf(element, 'ry'), width: 2 * numberOf(element, 'rx'),
      height: 2 * numberOf(element, 'ry') }
    case 'line': {
      const [x1, x2, y1, y2] = ['x1', 'x2', 'y1', 'y2'].map((name) => numberOf(element, name))
      return around([x1, x2], [y1, y2])
    }
    case 'polygon': {
      const values = (element.getAttribute('points') ?? '').split(/[\s,]+/).filter(Boolean).map(Number)
      return around(values.filter((_, index) => index % 2 === 0), values.filter((_, index) => index % 2 === 1))
    }
    case 'text': {
      const size = Number(element.getAttribute('font-size') ?? TEXT_SIZE)
      return { x: numberOf(element, 'x'), y: numberOf(element, 'y') - size, width: numberOf(element, 'textLength'),
        height: size + 3 }
    }
    default: return null
  }
}
