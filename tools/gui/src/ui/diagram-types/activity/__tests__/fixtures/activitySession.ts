/**
 * A canvas session over an activity diagram, for the activity canvas's tests: the structure the catalogue serves
 * (`tests/fixtures/structure_offers.json`, held to the domain by the server's own test), the kinds' labels, and a mint
 * whose ids count up from 1.
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { Schema } from 'effect'
import { DiagramStructureSchema } from '../../../../../domain/schemas/diagramStructure'
import { type StructureContent, structureContent } from '../../../../../domain/structureOffers'
import type { InsertionPoint } from '../../../../../domain/canvasPicture'
import type { CanvasSession } from '../../../../lib/structureCanvases'
import { pointId } from '../../activityPoints'

const { types } = JSON.parse(readFileSync(fileURLToPath(
  new URL('../../../../../../../../tests/fixtures/structure_offers.json', import.meta.url)), 'utf-8')) as {
  types: Record<string, { structure: unknown }>
}
export const structure = Schema.decodeUnknownSync(DiagramStructureSchema)(types['activity'].structure)

const LABELS: Readonly<Record<string, string>> = { swimlane: 'Lane', action: 'Action', decision: 'Decision',
  switch: 'Switch', fork: 'Fork', object_node: 'Object node', end: 'End', note: 'Note', partition: 'Partition',
  interruptible_region: 'Interruptible region' }

export const session = (content: StructureContent): CanvasSession => {
  let next = 0
  return { content, structure, findings: [], mint: (kind) => `${kind}-${++next}`, isNewDiagram: () => false,
    declared: () => ({ properties: [], represents: [] }), primitives: [], labelOf: (kind) => LABELS[kind] ?? kind }
}

export const edge = (connection: string, source: string, target: string, fields: Record<string, string> = {}) =>
  ({ id: `${connection}-${source}-${target}`, conn_type: connection, source, target, ...fields })

/** The "+" on `link` (or after the step `after`, ending a chain) in `lane`. */
export const plus = (link: string | null, lane: string, after: string | null = null): InsertionPoint => ({
  id: pointId({ link, after, lane, joins: [] }), x: 0, y: 0, container: lane, at: null, heading: `In ${lane}` })

/** You: Ask → System: Check → Store, with a decision Valid? whose arms are Fix and Store. */
export const diagram = (): StructureContent => structureContent({
  swimlane: [{ id: 'you', label: 'You' }, { id: 'sys', label: 'System' }],
  action: [{ id: 'a1', label: 'Ask' }, { id: 'a2', label: 'Check' }, { id: 'a3', label: 'Fix' },
    { id: 'a4', label: 'Store' }],
  decision: [{ id: 'd1', condition: 'Valid', then_label: 'yes', else_label: 'no' }],
}, [
  edge('step-in-lane', 'a1', 'you'), ...['a2', 'd1', 'a3', 'a4'].map((one) => edge('step-in-lane', one, 'sys')),
  edge('step-flow', 'a1', 'a2'), edge('step-flow', 'a2', 'd1'), edge('step-then', 'd1', 'a3'),
  edge('step-else', 'd1', 'a4'), edge('step-flow', 'a3', 'a4'),
])
