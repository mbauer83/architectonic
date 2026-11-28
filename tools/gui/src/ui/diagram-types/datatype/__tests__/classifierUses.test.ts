/**
 * DT-24 (E334), CC-B12: a classifier another diagram types fields by cannot be deleted here, and the canvas says so
 * before Save — what blocks it, each diagram named and linked, the alternative — alone and in a selection.
 */
import { describe, expect, it } from 'vitest'
import { Effect } from 'effect'
import type { DiagramDetail } from '../../../../domain/schemas/diagrams'
import { readClassifierUses } from '../classifierUses'
import { datatypeMenuAt, datatypeSelectionMenu } from '../datatypeMenus'
import { diagram, session } from './datatypeSession'

const here = 'DATATY@1.here'
const info = (type_id: string, label: string, host: string) => ({ type_id, label, kind: 'class', scope: 'engagement',
  host_diagram_id: host })
const catalogue = [info('id', 'Id', here), info('dia', 'Diagram', here), info('cs', 'ChangeSet', 'DATATY@2.cs')]
const service = {
  getDatatypeTypeUsages: (typeId: string) => Effect.succeed({ type_id: typeId, next_cursor: null, total: 0,
    items: typeId === 'id' ? [{ diagram_id: here, classifier_local_id: 'art', attr_name: 'artifact_id' },
      { diagram_id: 'DATATY@2.cs', classifier_local_id: 'cs', attr_name: 'target' }] : [] }),
  getDiagram: (id: string) => Effect.succeed({ artifact_id: id, name: 'Change Set Model' } as unknown as DiagramDetail),
}
const box = { x: 0, y: 0, width: 1, height: 1 }

describe('deleting a classifier another diagram types by (DT-24, CC-B12)', () => {
  it('is refused before Save, naming each diagram and what in it types by the classifier', async () => {
    await readClassifierUses(service, here, catalogue)
    const entry = datatypeMenuAt({ place: { node: 'id', kind: 'classifier', box }, point: null },
      session(diagram())).entries.at(-1)

    expect(entry?.follow && 'blocked' in entry.follow ? entry.follow.blocked : null).toEqual({
      title: 'Id cannot be deleted', reason: '1 other diagram types fields by it (E334).',
      places: [{ diagram: { id: 'DATATY@2.cs', name: 'Change Set Model' }, detail: 'ChangeSet.target' }],
      alternative: 'Retype those first; each name opens the diagram.',
    })
  })

  it('refuses a selection that holds it, and lets one that does not go', async () => {
    await readClassifierUses(service, here, catalogue)

    const holding = datatypeSelectionMenu(['id', 'dia'], session(diagram()))?.entries.at(-1)
    expect(holding?.follow && 'blocked' in holding.follow).toBe(true)
    const free = datatypeSelectionMenu(['dia', 'st'], session(diagram()))?.entries.at(-1)
    expect(free?.follow).toBeUndefined()
    expect(free?.commands.length).toBeGreaterThan(0)
  })
})
