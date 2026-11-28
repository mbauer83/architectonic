// @vitest-environment jsdom
/**
 * The canvas reads the sequence picture the renderer draws: `tests/fixtures/sequence_picture.json` is a real render
 * of every message sort (held to the renderer by `tests/rendering/test_sequence_picture_fixture.py`), and the reader
 * and the viewer's mapping are both asked about it here — so the pair is tested, not each side against its own idea.
 */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { nearestPoint, pointAt } from '../../../../domain/canvasPicture'
import { structureContent } from '../../../../domain/structureOffers'
import { readSequencePicture } from '../sequencePicture'
import { sequenceMapElements } from '../sequenceElementMapping'
import { makeEntity } from '../../../lib/__tests__/svgDomFakes'

// jsdom replaces the global URL, which `fileURLToPath` refuses: resolve from the module's own path string.
const fixture = JSON.parse(readFileSync(resolve(dirname(fileURLToPath(import.meta.url)),
  '../../../../../../../tests/fixtures/sequence_picture.json'), 'utf-8')) as {
  diagram_entities: Record<string, unknown>
  svg: string
}

const svg = (): Element => new DOMParser().parseFromString(fixture.svg, 'image/svg+xml').documentElement
const content = () => {
  const { _connections: links, ...entities } = fixture.diagram_entities
  return structureContent(entities, links)
}

describe('reading a sequence picture', () => {
  it('finds each lifeline head and every message that draws an arrow, and skips the one missing an end', () => {
    const reading = readSequencePicture(svg(), content())

    expect(reading).not.toBeNull()
    const messages = reading?.places.filter((place) => place.kind === 'message').map((place) => place.node)
    expect(messages).toEqual(['m1', 'm2', 'm3', 'm4', 'm6', 'm7', 'm8'])
    expect(new Set(reading?.places.filter((place) => place.kind === 'lifeline').map((place) => place.node)))
      .toEqual(new Set(['a', 'b', 'c']))
  })

  it('reads messages top to bottom', () => {
    const reading = readSequencePicture(svg(), content())
    const ys = reading?.places.filter((place) => place.kind === 'message').map((place) => place.box.y) ?? []

    expect(ys).toEqual([...ys].sort((a, b) => a - b))
  })

  it('offers a point between every two heads and on every stem between every two messages', () => {
    const reading = readSequencePicture(svg(), content())
    const heads = reading?.points.filter((point) => point.container === null) ?? []
    const onB = reading?.points.filter((point) => point.container === 'b') ?? []

    expect(heads.map((point) => point.heading)).toEqual([
      'Left of Author', 'Between Author and Write Surface', 'Between Write Surface and Store', 'Right of Store'])
    expect(onB).toHaveLength(8)
    expect(onB[0].at).toEqual({ index: 0 })
    expect(onB[2].at).toEqual({ after: 'm2' })
    expect(onB[2].heading).toBe('Write Surface, after ‘check’')
  })

  it('names the innermost place under a point and the nearest point within reach', () => {
    const reading = readSequencePicture(svg(), content())
    const message = reading?.places.find((place) => place.node === 'm3')
    const box = message?.box
    if (!reading || !box) throw new Error('unread')

    expect(pointAt(reading, box.x + box.width / 2, box.y + box.height / 2)?.node).toBe('m3')
    const slot = reading.points.find((point) => point.id === 'stem-b-1')
    if (!slot) throw new Error('no slot')
    expect(nearestPoint(reading.points, slot.x + 3, slot.y - 2, 12)?.id).toBe('stem-b-1')
    expect(nearestPoint(reading.points, slot.x + 300, slot.y, 12)).toBeNull()
  })

  it('reads nothing from a picture with an arrow too many: it offers nothing it cannot place', () => {
    const one = content()
    const fewer = { ...one, nodes: one.nodes.filter((node) => node.id !== 'm8') }

    expect(readSequencePicture(svg(), fewer)).toBeNull()
  })

  it('is read the same way by the viewer: each drawn message maps to its own arrow', () => {
    const root = svg()
    const ids = ['m1', 'm2', 'm3', 'm4', 'm5', 'm6', 'm7', 'm8']
    const { nodes } = sequenceMapElements(root as SVGSVGElement, {
      entities: ids.map((id) => makeEntity(`MSG@${id}`, id, 'message')), connections: [],
      diagramEntities: fixture.diagram_entities,
    })
    const arrows = [...root.querySelectorAll('g.message')]

    expect(ids.filter((id) => nodes.has(`MSG@${id}`))).toEqual(['m1', 'm2', 'm3', 'm4', 'm6', 'm7', 'm8'])
    expect(nodes.get('MSG@m7')?.[0]).toBe(arrows[5])
  })

  it('finds the fragments, the reference and the notes, an outer fragment around the one it holds (SQ-23)', () => {
    const places = readSequencePicture(svg(), content())?.places ?? []
    const box = (node: string) => places.find((place) => place.node === node)?.box

    expect(places.filter((place) => ['grouping', 'interaction_use', 'note'].includes(place.kind))
      .map((place) => place.node).sort()).toEqual(['g1', 'g2', 'n1', 'n2', 'r1'])
    const [outer, inner] = [box('g1'), box('g2')]
    expect(outer && inner && outer.y < inner.y && outer.y + outer.height > inner.y + inner.height).toBe(true)
    expect((box('n1')?.y ?? 0) < (box('n2')?.y ?? 0)).toBe(true)
  })

  it('selects a fragment where only it is under the pointer, and a message inside it where the message is', () => {
    const reading = readSequencePicture(svg(), content())
    const message = reading?.places.find((place) => place.node === 'm3')?.box
    const fragment = reading?.places.find((place) => place.node === 'g1')?.box

    expect(reading && message && pointAt(reading, message.x + message.width / 2, message.y + 2)?.node).toBe('m3')
    expect(reading && fragment && pointAt(reading, fragment.x + 4, fragment.y + 4)?.node).toBe('g1')
  })

  it('finds a box by the strip its name is drawn in, above the heads it frames, so it is named in place there', () => {
    const reading = readSequencePicture(svg(), content())
    const box = reading?.places.find((place) => place.node === 'x1')
    const heads = reading?.places.filter((place) => place.kind === 'lifeline' && ['a', 'b'].includes(place.node))
      .map((place) => place.box) ?? []
    if (!reading || !box) throw new Error('the box is not read')

    expect(box.kind).toBe('participant_box')
    expect(box.box.y + box.box.height).toBeLessThanOrEqual(Math.min(...heads.map((head) => head.y)))
    expect(pointAt(reading, box.box.x + box.box.width / 2, box.box.y + box.box.height / 2)?.node).toBe('x1')
    expect(reading.points.filter((point) => point.container === null)).toHaveLength(4)
  })

  it('reads no fragment at all where the drawn ones do not match the content', () => {
    const { _connections: links, ...entities } = fixture.diagram_entities
    const fewer = structureContent({ ...entities, grouping: [] }, links)

    expect(readSequencePicture(svg(), fewer)?.places.some((place) => place.kind === 'grouping')).toBe(false)
  })
})
