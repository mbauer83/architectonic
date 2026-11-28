/**
 * A scratchpad link runs through no other note and through no frame's title (owner's routing rule:
 * never a line through text). The README's scratchpad had a link through three notes.
 */
import { describe, expect, it } from 'vitest'
import type { Extent, Point } from '../../../domain/layout/geometry'
import { runsThroughText } from '../../../domain/layout/routeQuality'
import { MOST_NOTES_ROUTED, routedLinkPaths, roundedPath, titleBandOf, type PlacedFrame } from '../scratchpadLinkRouting'
import { linkPath } from '../scratchpadLinkGeometry'

const BOX = { width: 132, height: 120 }

// The README's picture, as `tools/media/seed_scratchpad_hero.py` lays it out.
const NOTES = new Map<string, Point>([
  ['n1', { x: 40, y: 60 }], ['n2', { x: 270, y: 60 }], ['n3', { x: 500, y: 60 }], ['n4', { x: 730, y: 60 }],
  ['n5', { x: 960, y: 60 }], ['n6', { x: 155, y: 190 }], ['n7', { x: 385, y: 190 }], ['n8', { x: 615, y: 190 }],
  ['n9', { x: 845, y: 190 }], ['n10', { x: 90, y: 440 }], ['n11', { x: 370, y: 440 }], ['n12', { x: 650, y: 440 }],
  ['n13', { x: 930, y: 440 }], ['n14', { x: 230, y: 570 }], ['n15', { x: 510, y: 570 }], ['n16', { x: 790, y: 570 }],
])
const LINKS = [
  ['l1', 'n1', 'n3'], ['l2', 'n2', 'n7'], ['l3', 'n3', 'n4'], ['l4', 'n6', 'n4'], ['l5', 'n8', 'n4'], ['l6', 'n7', 'n8'],
  ['l7', 'n5', 'n1'], ['l8', 'n9', 'n8'], ['l12', 'n14', 'n10'], ['l13', 'n15', 'n12'], ['l14', 'n16', 'n11'],
  ['l9', 'n4', 'n10'], ['l10', 'n9', 'n12'], ['l11', 'n6', 'n11'],
].map(([id, source, target]) => ({ id, source, target, decorated: [false, false] as const }))
const FRAMES: PlacedFrame[] = [
  { id: 'strategy', rect: { x: 0, y: 0, w: 1200, h: 340 }, label: 'Vision & strategy' },
  { id: 'portfolio', rect: { x: 0, y: 380, w: 1200, h: 340 }, label: 'Portfolio' },
]

const noteExtent = (at: Point): Extent => ({ left: at.x, top: at.y, right: at.x + BOX.width, bottom: at.y + BOX.height })

/** A path's points, its curves' control points included, which lie on the corners they round. */
const pointsOf = (path: string): Point[] => {
  const numbers = path.replace(/[MLQC,]/g, ' ').trim().split(/\s+/).map(Number)
  return numbers.flatMap((value, index) => (index % 2 === 0 ? [{ x: value, y: numbers[index + 1] }] : []))
}

describe('a scratchpad link', () => {
  const routed = routedLinkPaths(NOTES, LINKS, FRAMES, BOX)

  it('is routed, every one of them', () => {
    expect([...routed.keys()].sort()).toEqual(LINKS.map((link) => link.id).sort())
  })

  it('runs through no note but its own two, and through no frame title', () => {
    for (const link of LINKS) {
      const course = pointsOf(routed.get(link.id)!.path)
      for (const [id, at] of NOTES) {
        if (id === link.source || id === link.target) continue
        expect(runsThroughText(course, noteExtent(at)), `${link.id} through ${id}`).toBe(false)
      }
      for (const frame of FRAMES) {
        expect(runsThroughText(course, titleBandOf(frame)), `${link.id} through ${frame.label}`).toBe(false)
      }
    }
  })

  it('was drawn through other notes before it was routed', () => {
    // The curve it replaces, sampled: n5 → n1 runs straight along the first row, through n2–n4.
    const curve = pointsOf(linkPath(NOTES.get('n5')!, NOTES.get('n1')!, BOX))
    expect(runsThroughText(curve, noteExtent(NOTES.get('n3')!))).toBe(true)
  })

  it('keeps its curve on a pad too large to route on every rest', () => {
    const many = new Map([...Array(MOST_NOTES_ROUTED + 1).keys()].map((index) => [`m${index}`, { x: index * 200, y: 0 }]))
    expect(routedLinkPaths(many, [{ id: 'x', source: 'm0', target: 'm1', decorated: [false, false] }], [], BOX).size).toBe(0)
  })
})

describe('a rounded course', () => {
  it('keeps a straight course straight and rounds each bend inside its runs', () => {
    expect(roundedPath([{ x: 0, y: 0 }, { x: 100, y: 0 }])).toBe('M0.0,0.0 L100.0,0.0')
    expect(roundedPath([{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 8 }]))
      .toBe('M0.0,0.0 L90.0,0.0 Q100.0,0.0 100.0,4.0 L100.0,8.0')
  })
})
