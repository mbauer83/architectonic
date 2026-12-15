// @vitest-environment jsdom
/**
 * The lines a reader selects a relation by, on the diagram page and in a portable file (`connectionLines`): one
 * relation's line is pressable by its stroke, its arrowhead and its label, and where the wide strokes of two lines
 * lie under a press, the line running nearest it is chosen rather than the one painted last.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { lineAt, listenToLines, selectableLines } from '../connectionLines'

const SVG = 'http://www.w3.org/2000/svg'

/** A relation's group: a straight stroke from (x1, y) to (x2, y), an arrowhead and a label. */
const group = (svg: SVGSVGElement, y: number): SVGGElement => {
  const made = document.createElementNS(SVG, 'g')
  const stroke = document.createElementNS(SVG, 'path')
  stroke.setAttribute('d', `M0,${y} L100,${y}`)
  // jsdom draws nothing: the stroke's geometry is stated, on screen as in the picture.
  Object.assign(stroke, {
    getTotalLength: () => 100,
    getPointAtLength: (at: number) => ({ x: at, y }),
    getScreenCTM: () => ({ a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }),
  })
  made.append(stroke, document.createElementNS(SVG, 'polygon'), document.createElementNS(SVG, 'text'))
  svg.append(made)
  return made
}

const picture = () => {
  const svg = document.createElementNS(SVG, 'svg')
  document.body.append(svg)
  return { svg, upper: group(svg, 10), lower: group(svg, 20) }
}

const relation = (id: string) => ({ artifact_id: id })

afterEach(() => { document.body.replaceChildren(); vi.restoreAllMocks() })

describe('the lines a reader selects a relation by', () => {
  it('are the drawn groups of the relations it has a row for, each the first claiming relation\'s', () => {
    const { upper, lower } = picture()
    const lines = selectableLines(new Map([
      ['A', [upper]], ['B', [upper, lower]], ['unknown', [lower]],
    ]), [relation('A'), relation('B')])

    expect([...lines].map(([drawn, row]) => [drawn === upper ? 'upper' : 'lower', row.artifact_id]))
      .toEqual([['upper', 'A'], ['lower', 'B']])
  })

  it('select their relation by the line, the arrowhead or the label, and mark each line as pressable', () => {
    const { upper } = picture()
    const select = vi.fn<(row: { artifact_id: string }, drawn: SVGGElement) => void>()
    const drawn = Array.from(upper.children)
    listenToLines(new Map([[upper, relation('A')]]), select)

    for (const part of drawn) part.dispatchEvent(new MouseEvent('click', { bubbles: true }))

    expect(select).toHaveBeenCalledTimes(3)
    expect(select.mock.calls.every(([row, drawn]) => row.artifact_id === 'A' && drawn === upper)).toBe(true)
    expect(upper.getAttribute('data-conn-id')).toBe('A')
    expect(upper.querySelector('[data-conn-hit]')).not.toBeNull()
  })

  it('choose the line running nearest a press under two lines\' wide strokes, not the one painted last', () => {
    const { upper, lower } = picture()
    const lines = new Map([[upper, relation('A')], [lower, relation('B')]])
    listenToLines(lines, vi.fn())
    const hits = [lower, upper].map((drawn) => drawn.querySelector('[data-conn-hit]')!)
    Object.assign(document, { elementsFromPoint: () => hits })

    // Pressed on the lower line's wide stroke, nearer the upper line.
    const nearUpper = new MouseEvent('click', { clientX: 50, clientY: 13 })
    Object.defineProperty(nearUpper, 'target', { value: hits[0] })
    expect(lineAt(nearUpper, lower, lines)).toBe(upper)

    const nearLower = new MouseEvent('click', { clientX: 50, clientY: 18 })
    Object.defineProperty(nearLower, 'target', { value: hits[0] })
    expect(lineAt(nearLower, lower, lines)).toBe(lower)
  })

  it('keep a press on a label to the line it labels, whatever runs nearer', () => {
    const { upper, lower } = picture()
    const lines = new Map([[upper, relation('A')], [lower, relation('B')]])
    listenToLines(lines, vi.fn())
    const under = [lower.querySelector('text')!, upper.querySelector('[data-conn-hit]')!]
    Object.assign(document, { elementsFromPoint: () => under })

    const onLabel = new MouseEvent('click', { clientX: 50, clientY: 11 })
    Object.defineProperty(onLabel, 'target', { value: lower.querySelector('text') })
    expect(lineAt(onLabel, lower, lines)).toBe(lower)
  })
})
