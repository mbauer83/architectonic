// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'
import { archimateGlyphMarkup } from './glyphKey'

/** The types the palette listed with the generic square before they had glyphs of their own (03·2). */
const UNMARKED = ['and-junction', 'or-junction', 'collaboration', 'grouping', 'location'] as const

describe('the glyph a type is drawn with', () => {
  it('gives each of the five unmarked types a glyph of its own, none the generic square', () => {
    const generic = archimateGlyphMarkup('no-such-type')
    const drawn = UNMARKED.map((type) => archimateGlyphMarkup(type))
    expect(drawn.every((markup) => markup !== null && markup !== generic)).toBe(true)
    expect(new Set(drawn).size).toBe(UNMARKED.length)
  })

  it('draws a marked type as before, an unknown one as the generic square, and nothing for none', () => {
    expect(archimateGlyphMarkup('business-actor')).toContain('circle')
    expect(archimateGlyphMarkup('no-such-type')).toContain('rect')
    expect(archimateGlyphMarkup(null)).toBeNull()
  })
})

type Point = readonly [number, number]

/**
 * Points along an SVG arc from *from* to *to*, drawn as SVG draws it: radii too small for the chord are scaled up
 * until they span it (SVG 1.1, F.6.6). A glyph whose arcs were written with such radii bulged further than they read.
 */
const arcPoints = (from: Point, to: Point, rx: number, ry: number, large: boolean, sweep: boolean): Point[] => {
  const [x1, y1] = from
  const [x2, y2] = to
  const [mx, my] = [(x1 - x2) / 2, (y1 - y2) / 2]
  const scale = Math.max(1, Math.sqrt((mx * mx) / (rx * rx) + (my * my) / (ry * ry)))
  const [a, b] = [rx * scale, ry * scale]
  const root = Math.sqrt(Math.max(0, (a * a * b * b - a * a * my * my - b * b * mx * mx)
    / (a * a * my * my + b * b * mx * mx))) * (large === sweep ? -1 : 1)
  const [cx, cy] = [root * (a * my) / b + (x1 + x2) / 2, root * -(b * mx) / a + (y1 + y2) / 2]
  const start = Math.atan2((y1 - cy) / b, (x1 - cx) / a)
  let turn = Math.atan2((y2 - cy) / b, (x2 - cx) / a) - start
  if (sweep && turn < 0) turn += 2 * Math.PI
  if (!sweep && turn > 0) turn -= 2 * Math.PI
  return Array.from({ length: 65 }, (_, step) => {
    const angle = start + (turn * step) / 64
    return [cx + a * Math.cos(angle), cy + b * Math.sin(angle)] as const
  })
}

/** Every point a glyph's path passes through, for the commands the glyphs are written with. */
const pathPoints = (d: string): Point[] => {
  const points: Point[] = []
  let at: Point = [0, 0]
  let begun: Point = [0, 0]
  for (const [, command, raw] of d.matchAll(/([MmHhVvLlAaZz])([^MmHhVvLlAaZz]*)/g)) {
    const n = [...raw.matchAll(/-?\d*\.?\d+(?:e-?\d+)?/gi)].map(([value]) => Number(value))
    const relative = command === command.toLowerCase()
    const by = (x: number, y: number): Point => (relative ? [at[0] + x, at[1] + y] : [x, y])
    switch (command.toUpperCase()) {
      case 'M': case 'L':
        for (let i = 0; i + 1 < n.length; i += 2) {
          at = by(n[i], n[i + 1]); points.push(at)
          if (command.toUpperCase() === 'M' && i === 0) begun = at
        }
        break
      case 'H': for (const x of n) { at = [relative ? at[0] + x : x, at[1]]; points.push(at) } break
      case 'V': for (const y of n) { at = [at[0], relative ? at[1] + y : y]; points.push(at) } break
      case 'A':
        for (let i = 0; i + 6 < n.length; i += 7) {
          const to = by(n[i + 5], n[i + 6])
          points.push(...arcPoints(at, to, n[i], n[i + 1], n[i + 3] === 1, n[i + 4] === 1))
          at = to
        }
        break
      case 'Z': at = begun; break
    }
  }
  return points
}

/** How far a glyph's ink reaches each way, its stroke's half-width included. */
const inkOf = (markup: string, half = 0.65) => {
  const svg = new DOMParser().parseFromString(`<svg xmlns="http://www.w3.org/2000/svg">${markup}</svg>`, 'image/svg+xml')
  const num = (element: Element, name: string): number => Number(element.getAttribute(name) ?? 0)
  const points: Point[] = []
  for (const element of [...svg.documentElement.children]) {
    const tag = element.tagName
    if (tag === 'path') points.push(...pathPoints(element.getAttribute('d') ?? ''))
    if (tag === 'circle' || tag === 'ellipse') {
      const [rx, ry] = tag === 'circle' ? [num(element, 'r'), num(element, 'r')] : [num(element, 'rx'), num(element, 'ry')]
      points.push([num(element, 'cx') - rx, num(element, 'cy') - ry], [num(element, 'cx') + rx, num(element, 'cy') + ry])
    }
    if (tag === 'rect') {
      points.push([num(element, 'x'), num(element, 'y')],
        [num(element, 'x') + num(element, 'width'), num(element, 'y') + num(element, 'height')])
    }
  }
  const xs = points.map(([x]) => x)
  const ys = points.map(([, y]) => y)
  return { left: Math.min(...xs) - half, top: Math.min(...ys) - half, right: Math.max(...xs) + half,
    bottom: Math.max(...ys) + half }
}

describe('every glyph is drawn whole inside its box (owner walk 3, item 4)', () => {
  it('reaches no further than the 16-unit box it is drawn in, its stroke included, on any side', async () => {
    const { kinds } = (await import('./archimateGlyphs.json')).default as { kinds: Record<string, string> }
    const cut = Object.entries(kinds).flatMap(([kind, markup]) => {
      const ink = inkOf(markup)
      return ink.left < 0 || ink.top < 0 || ink.right > 16 || ink.bottom > 16
        ? [`${kind}: ${[ink.left, ink.top, ink.right, ink.bottom].map((value) => value.toFixed(2)).join(' ')}`] : []
    })
    // The service glyph's ends were arcs of radius 2.8 across a 7.8 chord: drawn as 3.9, the left one bulged
    // past the box's edge and was cut off, so the glyph stood open on its left in every list and diagram.
    expect(cut).toEqual([])
  })

  it('reads an arc as SVG draws it, scaling radii too small for its chord', () => {
    const ink = inkOf('<path d="M3.2 4.1h7.2a2.8 2.8 0 0 1 0 7.8H3.2a2.8 2.8 0 0 1 0-7.8z" />', 0)
    expect(ink.left).toBeCloseTo(-0.7, 1)
    expect(ink.right).toBeCloseTo(14.3, 1)
  })
})
