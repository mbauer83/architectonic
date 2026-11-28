/**
 * The diagrams a canvas session creates at Save (SQ-26): the ones its commands still name, and the commands with the
 * real ids where the placeholders stood.
 */
import { describe, expect, it } from 'vitest'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import { namedBy, withCreatedIds } from '../pendingDiagrams'

const pending = [{ id: 'new-1', name: 'Stage', diagramType: 'sequence' },
  { id: 'new-2', name: 'Undone', diagramType: 'sequence' }]
const reference: PartCommand = { op: 'diagram.part.create', node: 'r', kind: 'interaction_use',
  fields: { label: 'Stage', refers_to: 'new-1', lifeline_ids: ['a', 'b'] } }

describe('the diagrams a session creates at Save', () => {
  it('are the ones its commands still name: an undone reference takes its creation with it', () => {
    expect(namedBy([reference], pending).map((one) => one.id)).toEqual(['new-1'])
    expect(namedBy([], pending)).toEqual([])
  })

  it('are named by an edit too, wherever in its fields the id stands', () => {
    const edit: PartCommand = { op: 'diagram.part.edit', node: 'r', fields: { nested: [{ refers_to: 'new-2' }] } }

    expect(namedBy([edit], pending).map((one) => one.id)).toEqual(['new-2'])
  })

  it('are written by their real ids, the rest of each command as it was', () => {
    const edit: PartCommand = { op: 'diagram.part.edit', node: 'r', fields: { refers_to: 'new-1', label: 'new-1x' } }
    const remove: PartCommand = { op: 'diagram.part.remove', node: 'new-1' }

    expect(withCreatedIds([reference, edit, remove], new Map([['new-1', 'SEQ@1.a.stage']]))).toEqual([
      { ...reference, fields: { label: 'Stage', refers_to: 'SEQ@1.a.stage', lifeline_ids: ['a', 'b'] } },
      { op: 'diagram.part.edit', node: 'r', fields: { refers_to: 'SEQ@1.a.stage', label: 'new-1x' } },
      remove,
    ])
  })
})
