import { describe, expect, it } from 'vitest'
import { breachBoxes, introducedBreaches } from '../sessionBreaches'
import type { DiagramLayoutBreach } from '../../schemas/diagramParts'
import type { PictureReading } from '../../canvasPicture'

const OVER = 'two shapes drawn over each other'
const breach = (nodes: string[], areas: DiagramLayoutBreach['areas'] = []): DiagramLayoutBreach =>
  ({ defect: OVER, nodes, areas })

const reading: PictureReading = {
  places: [
    { node: 'doc', kind: 'classifier', box: { x: 0, y: 0, width: 100, height: 60 } },
    { node: 'tag', kind: 'classifier', box: { x: 200, y: 0, width: 80, height: 40 } },
  ],
  points: [],
}

describe('introducedBreaches', () => {
  it('is what the step brought: a breach the picture before it did not have', () => {
    const had = breach(['doc', 'tag'])
    const brought = breach(['tag', 'frontmatter'])

    expect(introducedBreaches([had], [had, brought])).toEqual([brought])
  })

  it('names the same breach the same whatever order its records come in', () => {
    expect(introducedBreaches([breach(['doc', 'tag'])], [breach(['tag', 'doc'])])).toEqual([])
  })
})

describe('breachBoxes', () => {
  it("marks each record's place, and a note no record draws where it is", () => {
    const boxes = breachBoxes([breach(['tag', 'doc'], [{ left: 220, top: 10, right: 300, bottom: 30 }])], reading)

    expect(boxes).toEqual([
      { x: 0, y: 0, width: 100, height: 60 },
      { x: 200, y: 0, width: 80, height: 40 },
      { x: 220, y: 10, width: 80, height: 20 },
    ])
  })
})
