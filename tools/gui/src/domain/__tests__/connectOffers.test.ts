/**
 * The chooser refuses what the server would refuse: `connectRefusal` is held to the `connect` answers of
 * `tests/fixtures/structure_offers.json`, which `tests/diagram_types/test_structure_offers_fixture.py` computes from
 * the domain's own evaluator — for every connection a facet about ends names, and every ordered pair of a scene's
 * nodes, whether drawing it introduces a refusal of those facets.
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { Schema } from 'effect'
import { describe, expect, it } from 'vitest'
import { connectRefusal } from '../connectOffers'
import { DiagramStructureSchema } from '../schemas/diagramStructure'
import { structureContent } from '../structureOffers'

interface Scene {
  readonly name: string
  readonly entities: unknown
  readonly connections: unknown
  readonly connect: Readonly<Record<string, readonly string[]>>
}

const { types } = JSON.parse(
  readFileSync(fileURLToPath(new URL('../../../../../tests/fixtures/structure_offers.json', import.meta.url)), 'utf-8'),
) as { types: Record<string, { structure: unknown; scenes: Scene[] }> }

const cases = Object.entries(types).flatMap(([type, { structure, scenes }]) =>
  scenes.map((scene) => ({ type, scene, structure: Schema.decodeUnknownSync(DiagramStructureSchema)(structure) })))

describe('what the chooser refuses, as the server would refuse it', () => {
  it.each(cases)('$type, $scene.name: every connection between every two nodes', ({ scene, structure }) => {
    const content = structureContent(scene.entities, scene.connections)

    const refused = Object.fromEntries(Object.keys(scene.connect).map((connection) => [connection,
      content.nodes.flatMap((source) => content.nodes
        .filter((target) => connectRefusal(content, structure, connection, source, target, (node) => node.id) !== null)
        .map((target) => `${source.id}>${target.id}`)).sort()]))

    expect(refused).toEqual(Object.fromEntries(Object.entries(scene.connect)
      .map(([connection, pairs]) => [connection, [...pairs].sort()])))
  })

  it('asks about every node kind a connection may join, so a scene with no pairs proves nothing alone', () => {
    expect(cases.some(({ scene }) => Object.values(scene.connect).some((pairs) => pairs.length > 0))).toBe(true)
  })
})
