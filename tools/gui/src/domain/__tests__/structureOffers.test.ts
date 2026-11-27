/**
 * The canvas offers what the server would accept: the TypeScript evaluator is held to
 * `tests/fixtures/structure_offers.json`, which `tests/diagram_types/test_structure_offers_fixture.py` holds to the
 * domain. Each type's structure is decoded through the client's own schema first, so the fixture also proves the
 * decoder reads what the catalogue serves.
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { Schema } from 'effect'
import { describe, expect, it } from 'vitest'
import { DiagramStructureSchema } from '../schemas/diagramStructure'
import { paletteOffer, placementOffers, startingCount, structureContent } from '../structureOffers'

interface Scene {
  readonly name: string
  readonly entities: unknown
  readonly connections: unknown
  readonly palette: Readonly<Record<string, { offered: boolean; prerequisite: string | null }>>
  readonly here: Readonly<Record<string, readonly string[]>>
}

const { types } = JSON.parse(
  readFileSync(fileURLToPath(new URL('../../../../../tests/fixtures/structure_offers.json', import.meta.url)), 'utf-8'),
) as { types: Record<string, { structure: unknown; scenes: Scene[] }> }

const cases = Object.entries(types).flatMap(([type, { structure, scenes }]) =>
  scenes.map((scene) => ({ type, scene, structure: Schema.decodeUnknownSync(DiagramStructureSchema)(structure) })))

describe('what the canvas offers, as the server would accept it', () => {
  it.each(cases)('$type, $scene.name: each kind on the Shapes panel', ({ scene, structure }) => {
    const content = structureContent(scene.entities, scene.connections)

    const answered = Object.fromEntries(structure.kinds.map((kind) => {
      const offer = paletteOffer(content, structure, kind)
      return [kind, { offered: offer.offered, prerequisite: offer.prerequisite?.kind ?? null }]
    }))

    expect(answered).toEqual(scene.palette)
  })

  it.each(cases)('$type, $scene.name: the add menu at every place', ({ scene, structure }) => {
    const content = structureContent(scene.entities, scene.connections)

    const answered = Object.fromEntries(Object.keys(scene.here).map((place) =>
      [place, placementOffers(content, structure, place === '' ? null : place)]))

    expect(answered).toEqual(scene.here)
  })

  it('creates a kind at its declared minimum when a fix creates it', () => {
    const activity = cases.find((one) => one.type === 'activity')

    expect(activity && startingCount(activity.structure, activity.structure.arrangement?.arrangement === 'banded-flow'
      ? activity.structure.arrangement.band : '')).toBe(2)
  })
})
