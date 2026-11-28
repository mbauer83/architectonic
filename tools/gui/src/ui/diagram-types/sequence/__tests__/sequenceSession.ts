/**
 * A sequence canvas session for the tests: the structure the catalogue serves (`tests/fixtures/structure_offers.json`,
 * held to the domain by the server's own test), the lifeline's declared kinds as the ui-config serves them, and a
 * small diagram — Shop → Bank ‘pay’, Bank → Ledger ‘charge’ — to build on.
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
export const structure = Schema.decodeUnknownSync(DiagramStructureSchema)(types['sequence'].structure)

export const KINDS = ['participant', 'actor', 'boundary', 'control', 'entity', 'database', 'queue']
export const LIFELINES = [{ id: 'a', label: 'Shop' }, { id: 'b', label: 'Bank' }, { id: 'c', label: 'Ledger' }]

export const ends = (message: string, from: string, to: string) => [
  { id: `${message}f`, conn_type: 'seq-from', source: message, target: from },
  { id: `${message}t`, conn_type: 'seq-to', source: message, target: to },
]

export const diagram = (extra: Readonly<Record<string, readonly unknown[]>> = {}): StructureContent =>
  structureContent(
    { lifeline: LIFELINES, message: [{ id: 'm1', label: 'pay' }, { id: 'm2', label: 'charge' }], ...extra },
    [...ends('m1', 'a', 'b'), ...ends('m2', 'b', 'c')])

const WORDS: Readonly<Record<string, string>> = {
  lifeline: 'Lifeline', message: 'Message', interaction_use: 'Reference', divider: 'Divider', delay: 'Delay',
  participant_box: 'Box', grouping: 'Grouping', note: 'Note',
}

export const session = (content: StructureContent): CanvasSession => {
  let next = 0
  return {
    content, structure, findings: [], mint: (kind) => `${kind}-${++next}`,
    labelOf: (kind) => WORDS[kind] ?? kind,
    isNewDiagram: (id) => id.startsWith('new-'),
    primitives: [],
    declared: (kind) => (kind === 'lifeline' ? {
      properties: [{ name: 'participant_type', schema: { type: 'string', enum: KINDS }, required: false }],
      represents: ['role', 'business-actor'],
    } : kind === 'message' ? {
      properties: [{ name: 'arrow', schema: { type: 'string', enum: ['sync', 'async'] }, required: false },
        { name: 'activate_target', schema: { type: 'boolean' }, required: false }],
      represents: [],
    } : { properties: [{ name: 'label', schema: { type: 'string' }, required: false }], represents: [] }),
  }
}
