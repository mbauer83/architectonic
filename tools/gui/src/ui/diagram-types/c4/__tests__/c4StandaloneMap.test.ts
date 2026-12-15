// @vitest-environment jsdom
/**
 * A standalone C4 view — items written in the diagram itself, bound to no model entity — is read as a model-backed
 * one is: each item is found by the alias the renderer draws it under, and each relation by its line. Its items'
 * records are listed under their local ids, which the picture does not draw, so neither was found: its page and its
 * portable file had nothing to select and no element to reach.
 *
 * `fixtures/standalone-container.svg` is a real render (PlantUML 1.2026.3) of the view
 * `fixtures/standalone-container.json` states, with the elements and relations its context read lists.
 */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { selectableLines } from '../../../lib/connectionLines'
import { c4MapElements } from '../c4ElementMapping'

const here = dirname(fileURLToPath(import.meta.url))
const view = JSON.parse(readFileSync(resolve(here, 'fixtures/standalone-container.json'), 'utf8')) as {
  diagram_entities: Record<string, unknown>
  entities: { artifact_id: string, artifact_type: string, display_alias: string, name: string }[]
  connections: { artifact_id: string, source_alias: string, target_alias: string, conn_type: string }[]
}
const svg = (): SVGSVGElement => new DOMParser().parseFromString(
  readFileSync(resolve(here, 'fixtures/standalone-container.svg'), 'utf8'), 'image/svg+xml')
  .documentElement as unknown as SVGSVGElement

describe('a standalone C4 view', () => {
  const map = c4MapElements(svg(), { entities: view.entities, connections: view.connections,
    diagramEntities: view.diagram_entities })

  it('finds every item it draws by the alias the renderer gives it', () => {
    expect(new Set(map.nodes.keys())).toEqual(new Set(view.entities.map((entity) => entity.artifact_id)))
  })

  it('selects each relation by its line', () => {
    const selected = [...selectableLines(map.edges, view.connections).values()].map((one) => one.artifact_id)

    expect(view.connections).toHaveLength(2)
    expect(new Set(selected)).toEqual(new Set(view.connections.map((one) => one.artifact_id)))
  })
})
