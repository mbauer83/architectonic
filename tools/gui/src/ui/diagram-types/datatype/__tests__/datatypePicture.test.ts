// @vitest-environment jsdom
/**
 * The canvas reads the data-type picture the renderer draws: `tests/fixtures/datatype_picture.json` is a real render
 * of every classifier kind, a package, every binary relation and an n-ary association (held to the renderer by
 * `tests/rendering/test_datatype_picture_fixture.py`) — so the reader is tested against the writer's output.
 */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { pointAt } from '../../../../domain/canvasPicture'
import { structureContent } from '../../../../domain/structureOffers'
import { readDatatypePicture } from '../datatypePicture'

const fixture = JSON.parse(readFileSync(resolve(dirname(fileURLToPath(import.meta.url)),
  '../../../../../../../tests/fixtures/datatype_picture.json'), 'utf-8')) as {
  diagram_entities: Record<string, unknown>
  svg: string
}

const svg = (): Element => new DOMParser().parseFromString(fixture.svg, 'image/svg+xml').documentElement
const content = () => {
  const { _connections: links, ...entities } = fixture.diagram_entities
  return structureContent(entities, links)
}

describe('reading a data-type picture', () => {
  it('finds every card, the package and the n-ary diamond once', () => {
    const reading = readDatatypePicture(svg(), content())

    const kinds = (kind: string) => reading?.places.filter((place) => place.kind === kind).map((place) => place.node)
    expect(new Set(kinds('classifier'))).toEqual(new Set(['art', 'dia', 'fm', 'aid', 'st', 'nm', 'emp', 'role']))
    expect(kinds('package')).toEqual(['core', 'arch'])
    expect(kinds('association_node')).toEqual(['nary'])
  })

  it('reads a package\'s box from its outline\'s points, not from the radii and flags of its rounded corners', () => {
    const reading = readDatatypePicture(svg(), content())
    const box = (node: string) => reading?.places.find((place) => place.node === node)?.box
    const members = ['art', 'dia'].map((node) => box(node))

    const core = box('core')
    expect(core).toBeDefined()
    members.forEach((member) => {
      expect(member && core && member.x >= core.x && member.x + member.width <= core.x + core.width).toBe(true)
    })
    expect(core && core.x > 2 && core.y > 2).toBe(true)
    const archive = box('arch')
    expect(archive && archive.x > 2 && archive.width < 200).toBe(true)
  })

  it('reads each drawn relation by its two ends, and never a membership, which is drawn as a frame', () => {
    const reading = readDatatypePicture(svg(), content())
    const relations = new Set(reading?.places.filter((place) => place.kind.startsWith('dt-')).map((one) => one.node))

    expect(relations).toEqual(new Set(['g1', 'c1', 's1', 'r1', 'e1', 'e2', 'e3']))
  })

  it('puts a "+" before each row and one at the bottom of a card that takes rows, none on a primitive', () => {
    const reading = readDatatypePicture(svg(), content())
    const pointsOf = (node: string) => reading?.points.filter((point) => point.container === node) ?? []

    expect(pointsOf('art').map((point) => point.at)).toEqual([0, 1, 2, 3].map((index) => ({ index })))
    expect(pointsOf('art')[2].heading).toBe('Inside Artifact, after ‘name’')
    expect(pointsOf('st')).toHaveLength(3)
    expect(pointsOf('emp')).toHaveLength(1)
    expect(pointsOf('aid')).toEqual([])
  })

  it('answers the card under a point inside the package that holds it', () => {
    const reading = readDatatypePicture(svg(), content())
    const card = reading?.places.find((place) => place.node === 'art')

    expect(card && reading ? pointAt(reading, card.box.x + 5, card.box.y + 5)?.node : null).toBe('art')
  })

  it('reads nothing where a classifier is not drawn', () => {
    const { _connections: links, ...entities } = fixture.diagram_entities
    const more = { ...entities, classifier: [...(entities['classifier'] as unknown[]), { id: 'ghost' }] }

    expect(readDatatypePicture(svg(), structureContent(more, links))).toBeNull()
  })
})
