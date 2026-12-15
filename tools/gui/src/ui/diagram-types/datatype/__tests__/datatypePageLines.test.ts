// @vitest-environment jsdom
/**
 * The diagram page finds a data-type relation's line as a portable file does: the page registers the type's element
 * map (`registerDatatypeElementMap`) when it registers the type, so the generic map — which knows nothing of the
 * aliases a data-type picture draws — is never asked. Over `tests/fixtures/datatype_picture.json`, a real render.
 */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { resolveElementMap } from '../../../lib/diagramViewerExtensions'
import { selectableLines } from '../../../lib/connectionLines'
import { register } from '..'

const fixture = JSON.parse(readFileSync(resolve(dirname(fileURLToPath(import.meta.url)),
  '../../../../../../../tests/fixtures/datatype_picture.json'), 'utf-8')) as {
  diagram_entities: Record<string, unknown>
  svg: string
}

type Row = Record<string, string>
const rows = (key: string): Row[] => (fixture.diagram_entities[key] as Row[] | undefined) ?? []

describe('a data-type picture on the diagram page', () => {
  it('selects each drawn relation by its line, as the portable file does', () => {
    register()
    const svg = new DOMParser().parseFromString(fixture.svg, 'image/svg+xml').documentElement as unknown as SVGSVGElement
    const entities = ['classifier', 'package', 'association_node'].flatMap((kind) => rows(kind).map((row) =>
      ({ artifact_id: row.id, artifact_type: kind, display_alias: row.id })))
    const connections = rows('_connections').map((row) =>
      ({ artifact_id: row.id, source_alias: row.source, target_alias: row.target }))

    const found = resolveElementMap('datatype', svg, { entities, connections })
    const selected = new Set([...selectableLines(found.edges, connections).values()].map((one) => one.artifact_id))

    expect(selected).toEqual(new Set(['g1', 'c1', 's1', 'r1', 'e1', 'e2', 'e3']))
  })
})
