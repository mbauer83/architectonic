/**
 * A data-type canvas session for the tests: the structure the catalogue serves (`tests/fixtures/structure_offers.json`,
 * held to the domain by the server's own test), the type's primitives, and a small diagram — Artifact (abstract, with
 * an identity `artifact_id` and a `name` typed by the Status enumeration), Diagram specializing it, a primitive Id and
 * an empty Folder package — to build on.
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { Schema } from 'effect'
import { DiagramStructureSchema } from '../../../../domain/schemas/diagramStructure'
import { type StructureContent, structureContent } from '../../../../domain/structureOffers'
import type { CanvasSession } from '../../../lib/structureCanvases'

const { types } = JSON.parse(readFileSync(fileURLToPath(
  new URL('../../../../../../../tests/fixtures/structure_offers.json', import.meta.url)), 'utf-8')) as {
  types: Record<string, { structure: unknown }>
}
export const structure = Schema.decodeUnknownSync(DiagramStructureSchema)(types['datatype'].structure)

export const CLASSIFIERS = [
  { id: 'art', label: 'Artifact', classifier_kind: 'class', is_abstract: true, identity: ['a1'],
    attributes: [{ id: 'a1', name: 'artifact_id', type: { kind: 'classifier', id: 'id' } },
      { id: 'a2', name: 'status', type: { kind: 'classifier', id: 'st' } }] },
  { id: 'dia', label: 'Diagram', classifier_kind: 'class', attributes: [] },
  { id: 'id', label: 'Id', classifier_kind: 'primitive' },
  { id: 'st', label: 'Status', classifier_kind: 'enumeration', literals: ['draft', 'accepted'] },
]

export const diagram = (extra: Readonly<Record<string, readonly unknown[]>> = {},
  links: readonly unknown[] = []): StructureContent =>
  structureContent({ classifier: CLASSIFIERS, package: [{ id: 'pk', label: 'Folder' }], ...extra },
    [{ id: 'g1', conn_type: 'dt-generalization', source: 'dia', target: 'art' }, ...links])

export const session = (content: StructureContent): CanvasSession => {
  let next = 0
  return {
    content, structure, findings: [], mint: (kind) => `${kind}-${++next}`,
    labelOf: (kind) => kind, isNewDiagram: () => false, primitives: ['String', 'Integer'],
    declared: () => ({ properties: [], represents: [] }),
  }
}
