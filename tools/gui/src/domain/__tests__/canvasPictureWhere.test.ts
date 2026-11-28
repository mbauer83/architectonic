/**
 * What the pointer means on a read picture (`whereIn`): the place under it and the insertion point it is at. A
 * lifeline's stem holds only its slots, so anywhere on it means the nearest slot; a lane holding steps has room of its
 * own away from its flows, where the lane itself is meant — so its band's menu ("Object node here") is reachable in a
 * lane that holds steps (coordinator decision, part 3 of canvas stage 4c).
 */
import { describe, expect, it } from 'vitest'
import { type PictureReading, whereIn } from '../canvasPicture'

const reading: PictureReading = {
  places: [
    { node: 'lane', kind: 'swimlane', box: { x: 0, y: 0, width: 200, height: 600 } },
    { node: 'step', kind: 'action', box: { x: 60, y: 100, width: 80, height: 30 } },
  ],
  points: [
    { id: 'p1', x: 100, y: 140, container: 'lane', at: { after: 'step' }, heading: 'In lane, after step' },
    { id: 'p2', x: 400, y: 50, container: null, at: null, heading: 'Here' },
  ],
}

describe('what the pointer means on a picture', () => {
  it('means the nearest of a place\'s own points anywhere in it, where they fill the place', () => {
    const where = whereIn(reading, 100, 550, { own: Number.POSITIVE_INFINITY, paper: 26 })

    expect(where.place?.node).toBe('lane')
    expect(where.point?.id).toBe('p1')
  })

  it('means the place itself away from its own points, where they are reached by hover only', () => {
    const far = whereIn(reading, 100, 550, { own: 26, paper: 26 })
    const near = whereIn(reading, 105, 150, { own: 26, paper: 26 })

    expect(far).toEqual({ place: reading.places[0], point: null })
    expect(near.point?.id).toBe('p1')
  })

  it('means the nearest point in reach over the paper', () => {
    expect(whereIn(reading, 410, 60, { own: 26, paper: 26 }).point?.id).toBe('p2')
    expect(whereIn(reading, 600, 300, { own: 26, paper: 26 })).toEqual({ place: null, point: null })
  })
})
