/**
 * The canvas's arrangement keeps the composer's box rule: a box holds its members because it grows to
 * hold them, moving a box carries what it holds, a stated size widens and never narrows, and the
 * layout block states only what differs from PlantUML's picture.
 */
import { describe, expect, it } from 'vitest'
import type { Extent } from '../geometry'
import {
  descendantsOf,
  drawnArrangement,
  fittedBoxes,
  moved,
  resized,
  leastSizeOf,
  resizedExtent,
} from '../canvasArrangement'
import { LINE_DRAWING, SHAPE_DRAWING } from './canvasDrawingFixtures'
import type { LayoutGeometry } from '../../schemas/diagramLayoutGeometry'
import { changedShapes, placementOf, textRegions } from '../canvasRouting'
import { withoutElements } from '../arrangementLayout'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })

/** A grouping holding two elements, one element outside it, and a relation between the outer two. */
const geometry: LayoutGeometry = {
  artifact_id: 'ARC@1.a.test',
  name: 'Test',
  canvas: at(0, 0, 600, 400),
  backdrop: [],
  surround: { drawn: { left: 0, top: 0, right: 0, bottom: 0 }, parts: [] },
  elements: [
    { alias: 'A', key: 'APP@1.a', label: 'A', extent: at(20, 40, 120, 80), inside: 'G', words: [], outside_label: undefined, drawing: SHAPE_DRAWING },
    { alias: 'B', key: 'APP@2.b', label: 'B', extent: at(140, 40, 240, 80), inside: 'G', words: [], outside_label: undefined, drawing: SHAPE_DRAWING },
    { alias: 'C', key: 'APP@3.c', label: 'C', extent: at(400, 40, 500, 80), inside: undefined, words: [], outside_label: undefined, drawing: SHAPE_DRAWING },
  ],
  boxes: [
    {
      alias: 'G', kind: 'authored-grouping', section: 'boxes', key: 'g-1', label: 'Group',
      extent: at(10, 10, 250, 90), inside: undefined,
      words: [{ text: 'Group', x: 110, y: 25, width: 30 }],
      title_band: at(86, 10, 164, 28), drawing: SHAPE_DRAWING,
    },
  ],
  relations: [
    {
      index: 0, key: 'r', source: 'B', target: 'C', decorated: [false, true],
      course: [[240, 60], [400, 60]], label: '', label_size: undefined, drawing: LINE_DRAWING,
    },
  ],
}

describe('the canvas arrangement', () => {
  it('fits a box round its members with the padding PlantUML gave it', () => {
    const boxes = fittedBoxes(geometry, drawnArrangement(geometry))
    expect(boxes.get('G')).toEqual(at(10, 10, 250, 90))
  })

  it('grows a box to hold a member dragged out of it', () => {
    const arrangement = moved(geometry, drawnArrangement(geometry), 'B', 100, 50)
    const box = fittedBoxes(geometry, arrangement).get('G')
    expect(box).toEqual(at(10, 10, 350, 140))
  })

  it('carries a box members with it', () => {
    const arrangement = moved(geometry, drawnArrangement(geometry), 'G', 30, 20)
    expect(arrangement.elements.get('A')).toEqual(at(50, 60, 150, 100))
    expect(arrangement.elements.get('C')).toEqual(at(400, 40, 500, 80))
    expect(fittedBoxes(geometry, arrangement).get('G')).toEqual(at(40, 30, 280, 110))
  })

  it('widens a box to a stated size and never narrows it below its members', () => {
    const grown = resized(geometry, drawnArrangement(geometry), 'G', at(10, 10, 400, 200))
    expect(fittedBoxes(geometry, grown).get('G')).toEqual(at(10, 10, 400, 200))
    const shrunk = resized(geometry, drawnArrangement(geometry), 'G', at(10, 10, 100, 50))
    expect(fittedBoxes(geometry, shrunk).get('G')).toEqual(at(10, 10, 250, 90))
  })

  it('draws a box round what is left when an element is removed from it, with the margins it had (B223 #62)', () => {
    const left = withoutElements(geometry, new Set(['B']))
    expect(fittedBoxes(left, drawnArrangement(left)).get('G')).toEqual(at(10, 10, 130, 90))
    // Twice removed is once removed: the margins are still those PlantUML drew.
    const again = withoutElements(left, new Set(['B']))
    expect(fittedBoxes(again, drawnArrangement(again)).get('G')).toEqual(at(10, 10, 130, 90))
  })

  it('lets a box an element left be stated no wider than what it had been drawn round', () => {
    const left = withoutElements(geometry, new Set(['B']))
    const narrowed = resized(left, drawnArrangement(left), 'G', at(10, 10, 180, 90))
    expect(fittedBoxes(left, narrowed).get('G')).toEqual(at(10, 10, 180, 90))
  })

  it('leaves a box that lost nothing as it was drawn', () => {
    const left = withoutElements(geometry, new Set(['C']))
    expect(left.boxes).toEqual(geometry.boxes)
  })

  it('names every shape a box holds', () => {
    expect(descendantsOf(geometry, 'G')).toEqual(['A', 'B'])
  })

  it('keeps a resize at least as large as it is told, from whichever side is dragged', () => {
    expect(resizedExtent(at(0, 0, 100, 50), 'se', 20, 10, 24)).toEqual(at(0, 0, 120, 60))
    expect(resizedExtent(at(0, 0, 100, 50), 'nw', 200, 200, 24)).toEqual(at(76, 26, 100, 50))
  })

  it('stops an element at its longest word and glyph across, and a box at what holds it open (A-02.08)', () => {
    const worded = {
      ...geometry,
      elements: geometry.elements.map((one) => (one.alias === 'A' ? { ...one, least_width: 67 } : one)),
    }
    expect(leastSizeOf(worded, 'A')).toEqual({ across: 67, down: 24 })
    expect(leastSizeOf(worded, 'B')).toEqual({ across: 24, down: 24 })
    expect(leastSizeOf(worded, 'G')).toEqual({ across: 1, down: 1 })
    expect(resizedExtent(at(20, 40, 120, 80), 'w', 200, 200, leastSizeOf(worded, 'A'))).toEqual(at(53, 40, 120, 80))
  })

  describe('an element whose label sets on more lines as it narrows (least_heights)', () => {
    // Its label sets on four lines at 60 across, two at 90 and one at 150: 64, 36 and 22 down with its padding.
    const worded = {
      ...geometry,
      elements: geometry.elements.map((one) => (one.alias === 'A'
        ? { ...one, least_width: 60, least_heights: [[60, 64], [90, 36], [150, 22]] as [number, number][] } : one)),
    }
    const least = leastSizeOf(worded, 'A')

    it('is not lowered below the lines its width sets its label on', () => {
      // 100 across holds the label on two lines: 36 down, whatever the drag asks.
      expect(resizedExtent(at(0, 0, 100, 80), 's', 0, -200, least)).toEqual(at(0, 0, 100, 36))
      // Wide enough for one line, it still keeps the least any element keeps.
      expect(resizedExtent(at(0, 0, 200, 80), 'n', 0, 200, least)).toEqual(at(0, 56, 200, 80))
    })

    it('is not narrowed past the width its height holds the label at', () => {
      // 40 down holds two lines, which need 90 across; at 70 down, four lines fit and 60 is the floor.
      expect(resizedExtent(at(0, 0, 200, 40), 'e', -300, 0, least)).toEqual(at(0, 0, 90, 40))
      expect(resizedExtent(at(0, 0, 200, 70), 'w', 300, 0, least)).toEqual(at(140, 0, 200, 70))
    })

    it('taken in by a corner, keeps the width the drag reaches and grows down to hold the label there', () => {
      expect(resizedExtent(at(0, 0, 200, 40), 'se', -130, -30, least)).toEqual(at(0, 0, 70, 64))
      expect(resizedExtent(at(0, 0, 200, 40), 'nw', 300, 300, least)).toEqual(at(140, -24, 200, 40))
    })

    it('keeps a width its height cannot hold the label at where no wider width would either', () => {
      expect(resizedExtent(at(0, 0, 200, 20), 'e', -50, 0, least)).toEqual(at(0, 0, 200, 20))
    })
  })

})

describe('the canvas picture as the router sees it', () => {
  it('names the shapes a change moved, boxes that grew among them', () => {
    const before = placementOf(geometry, drawnArrangement(geometry))
    const after = placementOf(geometry, moved(geometry, drawnArrangement(geometry), 'B', 100, 0))
    expect([...changedShapes(before, after)].sort()).toEqual(['B', 'G'])
  })

  it('keeps lines out of a box title band only as wide as the title, carried with the box', () => {
    const placement = placementOf(geometry, moved(geometry, drawnArrangement(geometry), 'G', 0, 30))
    // The title's words run 110..140; the band reaches BAND_MARGIN either side: a routing obstacle only.
    expect(textRegions(geometry, placement).get('band:G')).toEqual(at(86, 40, 164, 58))
  })

})
