// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { reachOf } from '../domain/diagramReading'
import { structureContent } from '../domain/structureOffers'
import { portableReadingFrom, readPortablePicture } from './portableReading'

const fixturePath = (name: string): string => resolve(dirname(fileURLToPath(import.meta.url)),
  '../../../../tests/fixtures', name)
const fixtures = JSON.parse(readFileSync(fixturePath('portable_structure_pictures.json'), 'utf8')) as
  Record<string, { picture: string, data: unknown }>

const svgOf = (picture: string): SVGSVGElement =>
  new DOMParser().parseFromString(picture, 'image/svg+xml').documentElement as unknown as SVGSVGElement

describe('reading a written portable file', () => {
  it.each([
    ['sequence', '#message/m3', 'Stock', 'Shop'],
    ['activity', '#conn/f1', 'Pick', 'Pack'],
    ['datatype', '#conn/g1', 'RushOrder', 'Order'],
  ])('walks the %s line from each end', (kind, relationSuffix, sourceName, targetName) => {
    const { picture, data } = fixtures[kind]
    const reading = portableReadingFrom(JSON.stringify(data))
    const { nodes, edges, relations } = readPortablePicture(svgOf(picture), reading)
    const source = reading.elements.find((element) => element.name === sourceName)?.artifact_id ?? ''
    const target = reading.elements.find((element) => element.name === targetName)?.artifact_id ?? ''
    const relation = reading.diagram_id + relationSuffix
    expect(nodes.has(source)).toBe(true)
    expect(nodes.has(target)).toBe(true)
    expect(edges.get(relation)?.length ?? 0).toBeGreaterThan(0)
    expect(reachOf([source], relations, { incoming: 0, outgoing: 1 }).relations.has(relation)).toBe(true)
    expect(reachOf([target], relations, { incoming: 1, outgoing: 0 }).relations.has(relation)).toBe(true)
  })

  it('finds the strokes through a branch, a lane crossing, a fork and its join', () => {
    const fixture = JSON.parse(readFileSync(fixturePath('activity_picture.json'), 'utf8')) as
      { diagram_entities: Record<string, unknown>, svg: string }
    const { _connections, ...entities } = fixture.diagram_entities
    const content = structureContent(entities, _connections)
    const flows = content.links.filter((link) => !['step-in-lane', 'step-contains', 'region-contains', 'step-note-of']
      .includes(link.connection))
    const reading = portableReadingFrom(JSON.stringify({
      diagram_type: 'activity', diagram_entities: entities,
      elements: content.nodes.map((node) => ({ artifact_id: node.id, artifact_type: node.kind, display_alias: node.id })),
      relations: flows.map((link) => ({ artifact_id: link.id, source: link.source, target: link.target,
        source_alias: link.source, target_alias: link.target, conn_type: link.connection })),
    }))
    const { edges, relations } = readPortablePicture(svgOf(fixture.svg), reading)
    // PlantUML skips the entry stroke for this cross-lane else arm. The region names
    // its interrupt target in the heading, with no stroke between them.
    const undrawn = ['step-else-d1-a3', 'region-interrupt-r1-a9']
    expect(flows.filter((link) => !edges.has(link.id)).map((link) => link.id)).toEqual(undrawn)
    expect(relations.map((relation) => relation.id)).not.toContain('region-interrupt-r1-a9')
  })
})
