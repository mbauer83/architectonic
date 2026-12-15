// @vitest-environment jsdom
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { reachOf } from '../domain/diagramReading'
import { structureContent } from '../domain/structureOffers'
import { flowOfferedBy, portableReadingFrom, readPortablePicture } from './portableReading'

const fixturePath = (name: string): string => resolve(dirname(fileURLToPath(import.meta.url)),
  '../../../../tests/fixtures', name)
const fixtures = JSON.parse(readFileSync(fixturePath('portable_structure_pictures.json'), 'utf8')) as
  Record<string, { picture: string, data: unknown }>

const svgOf = (picture: string): SVGSVGElement =>
  new DOMParser().parseFromString(picture, 'image/svg+xml').documentElement as unknown as SVGSVGElement

describe('reading a written portable file', () => {
  it.each([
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

  it('reads a sequence as the diagram page does: by what sets off what', () => {
    const { picture, data } = fixtures.sequence
    const reading = portableReadingFrom(JSON.stringify(data))
    const { nodes, relations, ends } = readPortablePicture(svgOf(picture), reading)
    const id = (name: string): string => reading.elements.find((element) => element.name === name)?.artifact_id ?? ''
    const [shop, stock, reserve, reserved, finished] = ['Shop', 'Stock', 'reserve', 'reserved', 'finished'].map(id)

    // A message is an element of the picture, as on the page, not a line between two lifelines.
    expect([shop, stock, reserve, reserved].every((one) => nodes.has(one))).toBe(true)
    const fromShop = reachOf([shop], relations, { incoming: 1, outgoing: 1 }, ends)
    expect(fromShop.outgoing).toEqual([reserve])
    expect(fromShop.incoming).toEqual([reserved])
    // The reply is set off by the message that made its sender active.
    expect(reachOf([reserve], relations, { incoming: 0, outgoing: 1 }, ends).outgoing).toEqual(expect.arrayContaining([stock, reserved]))
    // A return without stated ends is not followed.
    expect(reachOf([finished], relations, { incoming: 'all', outgoing: 'all' }, ends).outgoing).toEqual([])
  })

  it('selects a line where the type draws its relation as a group of its own, as the page\'s wiring does', () => {
    const linesOf = (kind: string) => {
      const reading = portableReadingFrom(JSON.stringify(fixtures[kind].data))
      return [...readPortablePicture(svgOf(fixtures[kind].picture), reading).lines.values()]
    }
    // A data-type association is a group of its own, and carries what the page's row for it says.
    expect(linesOf('datatype').map((relation) => [relation.conn_type, relation.source_name, relation.target_name]))
      .toEqual([['dt-generalization', 'RushOrder', 'Order']])
    // An activity's flows are loose strokes, gathered into a line each; a message is an element, not a line.
    const flows = linesOf('activity')
    expect(flows.length).toBeGreaterThan(0)
    expect(flows.every((relation) => relation.conn_type.startsWith('step-') && relation.source_name !== '')).toBe(true)
    expect(linesOf('sequence')).toEqual([])
  })

  it('offers flow where the type offers it, as the page does', () => {
    const offered = (kind: string): boolean => flowOfferedBy(portableReadingFrom(JSON.stringify(fixtures[kind].data)), false)
    expect(offered('sequence')).toBe(false)
    expect(offered('activity')).toBe(false)
    expect(flowOfferedBy(portableReadingFrom(JSON.stringify({
      diagram_type: 'archimate-layered', reading: { reach: 'Reach follows the relations.', flow: true, follows: null },
    })), false)).toBe(true)
    expect(flowOfferedBy(portableReadingFrom(JSON.stringify({
      diagram_type: 'archimate-layered', reading: { reach: 'Reach follows the relations.', flow: true, follows: null },
    })), true)).toBe(false)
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
