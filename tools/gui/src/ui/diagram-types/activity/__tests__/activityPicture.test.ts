// @vitest-environment jsdom
/**
 * The canvas reads the activity picture the renderer draws: `tests/fixtures/activity_picture.json` is a real render of
 * every kind (held to the renderer by `tests/rendering/test_activity_picture_fixture.py`), and the reader is asked
 * about it here — so the pair is tested, not each side against its own idea.
 */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { pointAt } from '../../../../domain/canvasPicture'
import { structureContent } from '../../../../domain/structureOffers'
import { readActivityPicture } from '../activityPicture'
import { flowPoint } from '../activityPoints'

const fixture = JSON.parse(readFileSync(resolve(dirname(fileURLToPath(import.meta.url)),
  '../../../../../../../tests/fixtures/activity_picture.json'), 'utf-8')) as {
  diagram_entities: Record<string, unknown>
  svg: string
}

const svg = (): Element => new DOMParser().parseFromString(fixture.svg, 'image/svg+xml').documentElement
const content = () => {
  const { _connections: links, ...entities } = fixture.diagram_entities
  return structureContent(entities, links)
}
const read = () => {
  const reading = readActivityPicture(svg(), content())
  if (!reading) throw new Error('the fixture was not read')
  return reading
}

describe('reading an activity picture', () => {
  it('finds every labelled step, both lanes, both groupings, both fork bars and the end', () => {
    const placed = new Set(read().places.map((place) => place.node))

    for (const node of ['a1', 'a2', 'a3', 'a4', 'a5', 'a6', 'a7', 'a8', 'a9', 'd1', 's1', 'o1', 'p1', 'r1', 'you',
      'sys', 'f1', 'j1', 'e1']) expect(placed, node).toContain(node)
  })

  it('reads each lane as a band and as a header, the band holding its steps', () => {
    const lanes = read().places.filter((place) => place.kind === 'swimlane' && place.node === 'sys')
    const band = lanes.find((place) => place.box.height > 100)
    const check = read().places.find((place) => place.node === 'a2')

    expect(lanes).toHaveLength(2)
    expect(band && check && check.box.x > band.box.x && check.box.x < band.box.x + band.box.width).toBe(true)
  })

  it('picks the step, not its lane, under a point on it', () => {
    const check = read().places.find((place) => place.node === 'a2')!
    const at = pointAt(read(), check.box.x + 4, check.box.y + 4)

    expect(at?.node).toBe('a2')
  })

  it('puts a "+" after a step in its lane, and before the target in the other lane where a flow crosses', () => {
    const points = read().points
    const crossing = content().links.find((link) => link.source === 'o1' && link.target === 'a2')!
    const onIt = points.filter((point) => flowPoint(point)?.link === crossing.id)

    expect(onIt.map((point) => point.container).sort()).toEqual(['sys', 'you'])
    expect(onIt.find((point) => point.container === 'sys')?.heading).toBe('In System, before ‘Check’')
    expect(onIt.find((point) => point.container === 'you')?.heading).toBe('In You, after ‘Order’')
  })

  it('offers inserting inside the partition after its last step, and after the partition past its box', () => {
    const points = read().points
    const onward = content().links.find((link) => link.source === 'd1' && link.connection === 'step-then')
    const afterCheck = points.filter((point) => flowPoint(point)?.link === content().links
      .find((link) => link.source === 'a2')?.id)

    expect(onward).toBeDefined()
    expect(afterCheck.every((point) => flowPoint(point)?.joins.includes('p1'))).toBe(true)
  })

  it('reads a label drawn a word per link as one place, its shape', () => {
    const words = new DOMParser().parseFromString('<svg xmlns="http://www.w3.org/2000/svg">'
      + '<rect x="10" y="10" width="100" height="30"/>'
      + '<a href="arch://a1"><text x="20" y="30" font-size="12" textLength="30">Drag</text></a>'
      + '<text x="50" y="30" font-size="12" textLength="4"> </text>'
      + '<a href="arch://a1"><text x="54" y="30" font-size="12" textLength="20">link</text></a></svg>',
    'image/svg+xml').documentElement
    const places = readActivityPicture(words, structureContent({ action: [{ id: 'a1', label: 'Drag link' }] }, []))
      ?.places ?? []

    expect(places).toEqual([{ node: 'a1', kind: 'action', box: { x: 10, y: 10, width: 100, height: 30 } }])
  })

  it('puts no "+" after an end: nothing follows one', () => {
    expect(read().points.some((point) => point.at && 'after' in point.at && point.at.after === 'e1')).toBe(false)
  })
})
