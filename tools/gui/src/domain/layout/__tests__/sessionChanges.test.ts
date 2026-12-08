/**
 * The rows of what Save would write name a relation's type as the picture draws it: `serving`, not the
 * catalogue's `archimate-serving` and not a hand-spelt "archimate serving".
 */
import { describe, expect, it } from 'vitest'
import { contentChanges } from '../sessionChanges'
import { stableEntityId } from '../../artifactId'

const named = (key: string) => ({ 'APP@1.a': 'Portal', 'APP@3.c': 'Ledger' })[stableEntityId(key)] ?? key

describe('the part commands of a session', () => {
  it('are rows of the diagram content, apart from the model\'s, in the order proposed', () => {
    const rows = contentChanges({
      commands: [
        { op: 'diagram.part.create', node: 'l1', kind: 'swimlane' },
        { op: 'model.element.rename', artifact_id: 'APP@1.a', name: 'Desk' },
        { op: 'diagram.part.create', node: 'a1', kind: 'action', fields: { label: 'Ship' } },
      ],
    }, new Set(), { alias: named, instance: named, box: named })

    expect(rows.filter((row) => row.content).map((row) => row.text)).toEqual(['Add swimlane', 'Add action “Ship”'])
    expect(rows.filter((row) => row.model).map((row) => row.text)).toEqual(['Rename element: Desk'])
  })

  it('name a kind by the type\'s own label and a part inside a node by its name', () => {
    const labels: Readonly<Record<string, string>> = { interaction_use: 'Reference' }
    const rows = contentChanges({
      commands: [
        { op: 'diagram.part.create', node: 'r1', kind: 'interaction_use' },
        { op: 'diagram.subpart.remove', node: 'c1', collection: 'attributes', part: 'a1' },
      ],
    }, new Set(), {
      alias: named, instance: (key) => (key === 'c1' ? 'Artifact' : key), box: named,
      kind: (kind) => labels[kind] ?? kind, part: (_node, part) => (part === 'a1' ? 'name' : part),
    })

    expect(rows.map((row) => row.text)).toEqual(['Add reference', 'Remove Artifact.name'])
  })
})

describe('the rows of a session', () => {
  it('name a relation by its ends and the type the picture draws', () => {
    const rows = contentChanges(
      {
        drawnRelations: ['APP@1.a---APP@3.c@@archimate-access'],
        commands: [{
          op: 'model.relation.create', artifact_id: 'APP@1.a---APP@3.c@@archimate-serving',
          description: '', src_multiplicity: '', tgt_multiplicity: '',
        }],
      },
      new Set(), { alias: named, instance: named, box: (grouping) => grouping },
    )
    expect(rows.map((row) => row.text)).toEqual([
      'Drawn from the model: Portal — access → Ledger',
      'Create relationship: Portal — serving → Ledger',
    ])
  })

  it('name a label typed on a relation once, with its last text, unless it came with a relation change', () => {
    const rows = contentChanges(
      {
        overlays: [
          { artifact_id: 'APP@1.a---APP@3.c@@archimate-flow', label: 'orders' },
          { artifact_id: 'APP@1.a.portal---APP@3.c@@archimate-flow', label: 'orders, daily' },
          { artifact_id: 'APP@3.c---APP@1.a@@archimate-access', label: '' },
          { artifact_id: 'APP@1.a---APP@3.c@@archimate-serving', label: 'drawn with it' },
        ],
        drawnRelations: ['APP@1.a---APP@3.c@@archimate-serving'],
      },
      new Set(), { alias: named, instance: named, box: (grouping) => grouping },
    )
    expect(rows.map((row) => row.text)).toEqual([
      'Drawn from the model: Portal — serving → Ledger',
      'Label on this diagram: Portal — flow → Ledger — “orders, daily”',
      'Label taken off this diagram: Ledger — access → Portal',
    ])
  })
})

describe('a line taken off the diagram, or deleted from the model (B201)', () => {
  it('is a row that says the model keeps it, apart from the deletion Save writes to the model', () => {
    const rows = contentChanges({
      undrawnRelations: ['APP@1.a---APP@3.c@@archimate-access'],
      commands: [{ op: 'model.relation.delete', artifact_id: 'APP@1.a---APP@3.c@@archimate-serving' }],
    }, new Set(), { alias: named, instance: named, box: named })

    expect(rows.filter((row) => !row.model).map((row) => row.text))
      .toEqual(['Removed from the diagram: Portal — access → Ledger — it stays in the model'])
    expect(rows.filter((row) => row.model).map((row) => row.text))
      .toEqual(['Delete from model: Portal — serving → Ledger'])
  })
})
