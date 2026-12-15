/**
 * The canvas counts each rule a line breaks, by the tier the rules state — not a tier of its own.
 */
import { describe, expect, it } from 'vitest'
import type { Extent, Point } from '../geometry'
import { RULE_TIERS, runIndex, runsAlong, runsAlongIn } from '../routeQuality'
import { breachFinding, breachSentence, breachesOf, countByTier, distinctBreaches, findingsOn, tierOf } from '../canvasBreaches'
import { LINE_DRAWING, SHAPE_DRAWING } from './canvasDrawingFixtures'
import type { LayoutGeometry } from '../../schemas/diagramLayoutGeometry'
import { fullPass, placementOf, textRegions } from '../canvasRouting'
import { drawnArrangement } from '../canvasArrangement'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })

const geometry: LayoutGeometry = {
  artifact_id: 'ARC@1.a.test',
  name: 'Test',
  canvas: at(0, 0, 600, 400),
  backdrop: [],
  surround: { drawn: { left: 0, top: 0, right: 0, bottom: 0 }, parts: [] },
  elements: [
    { alias: 'S', key: 'APP@1.s', label: 'S', extent: at(0, 100, 80, 140), inside: undefined, words: [], outside_label: undefined, drawing: SHAPE_DRAWING },
    { alias: 'T', key: 'APP@2.t', label: 'T', extent: at(400, 100, 480, 140), inside: undefined, words: [], outside_label: undefined, drawing: SHAPE_DRAWING },
    { alias: 'X', key: 'APP@3.x', label: 'X', extent: at(200, 90, 260, 150), inside: undefined, words: [], outside_label: undefined, drawing: SHAPE_DRAWING },
  ],
  boxes: [],
  relations: [
    { index: 0, key: 'r', source: 'S', target: 'T', decorated: [false, true], course: [], label: '', label_size: undefined, drawing: LINE_DRAWING },
  ],
}

const placement = placementOf(geometry, drawnArrangement(geometry))
const text = textRegions(geometry, placement)

describe('the canvas breaches', () => {
  it('takes the readability tiers from the rules as stated', () => {
    for (const [rule, tier] of Object.entries(RULE_TIERS)) {
      if (rule === 'text' || rule === 'bend-at-an-end' || rule === 'runs-along' || rule === 'jog') {
        expect(tierOf(rule)).toBe(tier)
      }
    }
    expect(tierOf('crosses-an-element')).toBe('hard')
    expect(tierOf('unroutable')).toBe('hard')
  })

  it('reports a line straight through another element as hard', () => {
    const through: Point[] = [{ x: 80, y: 120 }, { x: 400, y: 120 }]
    const breaches = breachesOf(geometry, placement, new Map([[0, through]]), text)
    expect(breaches.map((one) => one.rule)).toContain('crosses-an-element')
    expect(countByTier(breaches).hard).toBeGreaterThan(0)
  })

  it('reports a jog as soft', () => {
    const jogging: Point[] = [
      { x: 80, y: 120 }, { x: 150, y: 120 }, { x: 150, y: 60 }, { x: 160, y: 60 }, { x: 160, y: 30 },
      { x: 300, y: 30 }, { x: 300, y: 120 }, { x: 400, y: 120 },
    ]
    const breaches = breachesOf(geometry, placement, new Map([[0, jogging]]), text)
    expect(breaches.filter((one) => one.rule === 'jog').every((one) => one.tier === 'soft')).toBe(true)
    expect(countByTier(breaches).soft).toBeGreaterThan(0)
  })

  it('reports a relation the router could not reach as unroutable', () => {
    const breaches = breachesOf(geometry, placement, new Map(), text, new Set([0]))
    expect(breaches.map((one) => one.rule)).toEqual(['unroutable'])
  })

  it('finds nothing hard on the route the router itself chose', () => {
    const routed = fullPass(geometry, placement)
    const courses = new Map([...routed.routes].map(([key, one]) => [Number(key), one.course]))
    const breaches = breachesOf(geometry, placement, courses, text, new Set(routed.unroutable.map(Number)))
    expect(countByTier(breaches).hard).toBe(0)
  })
})

describe('what an outlined shape is told', () => {
  const unroutable = breachesOf(geometry, placement, new Map(), text, new Set([0]))

  it('says what the line breaks and what to do, on the outline of each of its ends', () => {
    const told = 'S → T has no route that keeps every rule. Move the two elements further apart, or give the line bends by hand.'
    expect(breachFinding(unroutable[0], geometry)).toBe(told)
    expect(findingsOn(unroutable, 'S', geometry)).toEqual([told])
    expect(findingsOn(unroutable, 'T', geometry)).toEqual([told])
  })

  it('tells a shape no line outlines nothing, nor of a breach marked along a stretch of line', () => {
    const through: Point[] = [{ x: 80, y: 120 }, { x: 400, y: 120 }]
    const crossing = breachesOf(geometry, placement, new Map([[0, through]]), text)
    expect(findingsOn(unroutable, 'X', geometry)).toEqual([])
    expect(findingsOn(crossing, 'S', geometry)).toEqual([])
  })

  it('says each finding once, however often it was found', () => {
    expect(findingsOn([...unroutable, ...unroutable], 'S', geometry)).toHaveLength(1)
  })
})

describe('boxes drawn over each other (B200 4.6)', () => {
  const box = (alias: string, kind: 'domain' | 'type' | 'authored-grouping', label: string, extent: Extent,
    inside?: string): LayoutGeometry['boxes'][number] => ({
    alias, kind, section: 'boxes', key: alias, label, extent, inside, words: [], title_band: undefined,
    rule: undefined, holds_nothing: undefined, drawing: SHAPE_DRAWING,
  })
  const boxed = (boxes: LayoutGeometry['boxes']): LayoutGeometry => ({ ...geometry, relations: [], boxes })
  const found = (drawn: LayoutGeometry) => {
    const where = placementOf(drawn, drawnArrangement(drawn))
    return { drawn, breaches: breachesOf(drawn, where, new Map(), textRegions(drawn, where)) }
  }

  it('names an own box over a layer box once, by kind as well as label, and marks the area both cover', () => {
    const { drawn, breaches } = found(boxed([
      box('G1', 'authored-grouping', 'Card domain', at(0, 0, 300, 200)),
      box('DOM_application', 'domain', 'Application', at(250, 150, 600, 400)),
    ]))
    expect(breaches).toHaveLength(1)
    expect(breaches[0]).toMatchObject({ rule: 'boxes-overlap', tier: 'soft', boxes: ['G1', 'DOM_application'] })
    expect(breaches[0].area).toEqual(at(250, 150, 300, 200))
    expect(breachSentence(breaches[0], drawn)).toBe(
      'The box “Card domain” overlaps the automatic layer box “Application”',
    )
  })

  it('tells two boxes of one label apart by their kind', () => {
    const { drawn, breaches } = found(boxed([
      box('DOM_application', 'domain', 'Application', at(0, 0, 300, 200)),
      box('G1', 'authored-grouping', 'Application', at(250, 150, 600, 400)),
    ]))
    expect(breachSentence(breaches[0], drawn)).toBe(
      'The automatic layer box “Application” overlaps the box “Application”',
    )
  })

  it('reports no box drawn inside another, at any depth', () => {
    const { breaches } = found(boxed([
      box('DOM_business', 'domain', 'Business', at(0, 0, 400, 300)),
      box('G1', 'authored-grouping', 'Desk', at(20, 40, 380, 280), 'DOM_business'),
      box('TYPE_1', 'type', 'Actors', at(40, 80, 200, 200), 'G1'),
    ]))
    expect(breaches).toEqual([])
  })

  it('reports neither two boxes that share a border nor two apart', () => {
    const { breaches } = found(boxed([
      box('A', 'authored-grouping', 'A', at(0, 0, 100, 100)),
      box('B', 'authored-grouping', 'B', at(100, 0, 200, 100)),
      box('C', 'authored-grouping', 'C', at(300, 0, 400, 100)),
    ]))
    expect(breaches).toEqual([])
  })

  it('counts an overlap as soft: nothing is refused for it', () => {
    const { breaches } = found(boxed([
      box('A', 'authored-grouping', 'A', at(0, 0, 100, 100)),
      box('B', 'authored-grouping', 'B', at(50, 50, 200, 200)),
    ]))
    expect(countByTier(breaches)).toEqual({ hard: 0, soft: 1 })
    expect(distinctBreaches([...breaches, ...breaches])).toHaveLength(1)
  })
})

describe('runs along, asked of a whole picture at once', () => {
  it('finds what asking each line against every other finds', () => {
    let seed = 7
    const next = (below: number): number => {
      seed = (seed * 1103515245 + 12345) % 2147483648
      return seed % below
    }
    const courses = new Map<number, Point[]>(Array.from({ length: 60 }, (_, index) => {
      const points: Point[] = [{ x: next(40) * 10, y: next(40) * 10 }]
      for (let turn = 0; turn < 4; turn += 1) {
        const last = points[points.length - 1]
        points.push(turn % 2 === 0
          ? { x: next(40) * 10 + next(3), y: last.y }
          : { x: last.x, y: next(40) * 10 + next(3) })
      }
      return [index, points]
    }))
    const borders = [at(0, 0, 100, 60), at(150, 150, 300, 260), at(42, 300, 61, 390)]
    const index = runIndex(courses, borders)
    let found = 0
    for (const [own, course] of courses) {
      const others = [...courses].filter(([one]) => one !== own).map(([, other]) => other)
      const every = runsAlong(course, others, borders)
      found += every.length
      expect(runsAlongIn(course, index, own)).toEqual(every)
    }
    expect(found).toBeGreaterThan(0)
  })
})

describe('two connected elements drawn over each other', () => {
  const element = (alias: string, extent: Extent, inside?: string): LayoutGeometry['elements'][number] => ({
    alias, key: `APP@1.${alias}`, label: alias, extent, inside, words: [], outside_label: undefined,
    drawing: SHAPE_DRAWING,
  })
  const line = (source: string, target: string): LayoutGeometry['relations'][number] => ({
    index: 0, key: 'r', source, target, decorated: [false, true], course: [], label: '', label_size: undefined,
    drawing: LINE_DRAWING,
  })
  const overlaps = (drawn: LayoutGeometry) => {
    const where = placementOf(drawn, drawnArrangement(drawn))
    return breachesOf(drawn, where, new Map(), textRegions(drawn, where)).filter((one) => one.rule === 'ends-overlap')
  }

  it('reports two siblings drawn on top of each other', () => {
    const drawn: LayoutGeometry = {
      ...geometry, boxes: [],
      elements: [element('A', at(100, 100, 220, 160)), element('B', at(120, 110, 240, 170))],
      relations: [line('A', 'B')],
    }
    expect(overlaps(drawn)).toHaveLength(1)
  })

  it('does not report a part drawn inside its container, at any depth: it is where it belongs', () => {
    const container = (alias: string, extent: Extent, inside?: string): LayoutGeometry['boxes'][number] => ({
      alias, kind: 'element', section: 'elements', key: `APP@1.${alias}`, label: alias, extent, inside, words: [],
      title_band: undefined, rule: undefined, holds_nothing: undefined, drawing: SHAPE_DRAWING,
    })
    const nested: LayoutGeometry = {
      ...geometry,
      boxes: [container('WHOLE', at(50, 50, 450, 350)), container('PART', at(80, 100, 400, 320), 'WHOLE')],
      elements: [element('INNER', at(120, 160, 240, 220), 'PART')],
      relations: [line('INNER', 'WHOLE')],
    }
    expect(overlaps(nested)).toEqual([])
    expect(overlaps({ ...nested, relations: [line('WHOLE', 'PART')] })).toEqual([])
  })
})
