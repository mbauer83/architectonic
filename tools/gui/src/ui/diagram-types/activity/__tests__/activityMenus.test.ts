/**
 * What the activity canvas offers at each place (AC-1, AC-3, AC-4, AC-8, AC-12, AC-14, AC-22, AC-24, AC-25, AC-27,
 * AC-28), from the structure the catalogue serves (`tests/fixtures/structure_offers.json`, held to the domain by the
 * server's own test).
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { Schema } from 'effect'
import { describe, expect, it } from 'vitest'
import { DiagramStructureSchema } from '../../../../domain/schemas/diagramStructure'
import { type StructureContent, structureContent } from '../../../../domain/structureOffers'
import type { CanvasSession } from '../../../lib/structureCanvases'
import { activityMenuAt } from '../activityMenus'
import { activityKeyRefusal, activitySelectionMenu } from '../activityOrder'
import { pointId } from '../activityPoints'

const { types } = JSON.parse(readFileSync(fileURLToPath(
  new URL('../../../../../../../tests/fixtures/structure_offers.json', import.meta.url)), 'utf-8')) as {
  types: Record<string, { structure: unknown }>
}
const structure = Schema.decodeUnknownSync(DiagramStructureSchema)(types['activity'].structure)

const LABELS: Readonly<Record<string, string>> = { swimlane: 'Lane', action: 'Action', decision: 'Decision',
  switch: 'Switch', fork: 'Fork', object_node: 'Object node', end: 'End', note: 'Note', partition: 'Partition',
  interruptible_region: 'Interruptible region' }
const session = (content: StructureContent): CanvasSession => {
  let next = 0
  return { content, structure, findings: [], mint: (kind) => `${kind}-${++next}`, isNewDiagram: () => false,
    declared: () => ({ properties: [], represents: [] }), primitives: [], labelOf: (kind) => LABELS[kind] ?? kind }
}
const edge = (connection: string, source: string, target: string) =>
  ({ id: `${connection}-${source}-${target}`, conn_type: connection, source, target })
/** You: Ask → System: Check → Store, with a decision Valid? whose arms are Fix and Store. */
const diagram = (): StructureContent => structureContent({
  swimlane: [{ id: 'you', label: 'You' }, { id: 'sys', label: 'System' }],
  action: [{ id: 'a1', label: 'Ask' }, { id: 'a2', label: 'Check' }, { id: 'a3', label: 'Fix' },
    { id: 'a4', label: 'Store' }],
  decision: [{ id: 'd1', condition: 'Valid', then_label: 'yes', else_label: 'no' }],
}, [
  edge('step-in-lane', 'a1', 'you'), ...['a2', 'd1', 'a3', 'a4'].map((one) => edge('step-in-lane', one, 'sys')),
  edge('step-flow', 'a1', 'a2'), edge('step-flow', 'a2', 'd1'), edge('step-then', 'd1', 'a3'),
  edge('step-else', 'd1', 'a4'), edge('step-flow', 'a3', 'a4'),
])
const plus = (link: string | null, lane: string, after: string | null = null) => ({
  id: pointId({ link, after, lane, joins: [] }), x: 0, y: 0, container: lane, at: null, heading: `In ${lane}` })
const labels = (entries: readonly { label: string }[]) => entries.map((entry) => entry.label)

describe('the activity add menu', () => {
  it('AC-1: with no lane, offers two lanes here, or two lanes with an action in the first — each one step', () => {
    const menu = activityMenuAt({ place: null, point: null }, session(structureContent({}, [])))

    expect(menu.heading).toBe('Here')
    expect(labels(menu.entries)).toEqual(['Two lanes here', 'Two lanes, with an action in the first'])
    expect(menu.entries[0].commands.map((one) => one.op === 'diagram.part.create' && one.kind))
      .toEqual(['swimlane', 'swimlane'])
    expect(menu.entries[1].commands.map((one) => one.op === 'diagram.part.create' && one.kind))
      .toEqual(['swimlane', 'swimlane', 'action'])
    expect(menu.entries[0].names).toBe(menu.entries[0].commands[0].op === 'diagram.part.create'
      ? menu.entries[0].commands[0].node : null)
  })

  it('AC-4: above the lanes, only another lane at the right end', () => {
    const menu = activityMenuAt({ place: null, point: null }, session(diagram()))

    expect(menu.heading).toBe('Above the lanes')
    expect(labels(menu.entries)).toEqual(['Lane at the right end'])
    expect(menu.entries[0].commands[0]).toMatchObject({ kind: 'swimlane', at: { index: 2 } })
  })

  it('AC-3: on a flow, the step kinds and a note on the step before; no End where a step follows', () => {
    const menu = activityMenuAt({ place: null, point: plus('step-flow-a1-a2', 'you') }, session(diagram()))

    expect(labels(menu.entries)).toEqual(['Action', 'Decision', 'Switch', 'Fork', 'Object node', 'Note on ‘Ask’'])
    expect(menu.entries.map((entry) => entry.key ?? null).slice(0, 4)).toEqual(['A', 'D', null, 'F'])
  })

  it('offers an End where nothing follows', () => {
    const menu = activityMenuAt({ place: null, point: plus(null, 'sys', 'a4') }, session(diagram()))

    expect(labels(menu.entries)).toContain('End')
  })

  it('AC-8: inserts in the "+"s own lane, spliced into the flow, and names the new step in place', () => {
    const [action] = activityMenuAt({ place: null, point: plus('step-flow-a1-a2', 'sys') }, session(diagram())).entries
    const [disconnect, create] = action.commands

    expect(create).toMatchObject({ op: 'diagram.part.create', kind: 'action', fields: { label: '' }, ends: [
      { connection: 'step-in-lane', node: 'sys' },
      { connection: 'step-flow', node: 'a1', direction: 'in' },
      { connection: 'step-flow', node: 'a2', direction: 'out' },
    ] })
    expect(disconnect).toEqual({ op: 'diagram.part.disconnect', link: 'step-flow-a1-a2' })
    expect(action.names).toBe(create.op === 'diagram.part.create' ? create.node : null)
  })

  it('AC-11: a decision dropped on a flow has two empty arms meeting where the flow went, and no invented labels', () => {
    const entries = activityMenuAt({ place: null, point: plus('step-flow-a1-a2', 'you') }, session(diagram())).entries
    const decision = entries.find((entry) => entry.kind === 'decision')!

    expect(decision.commands[1]).toMatchObject({ fields: { condition: '', then_label: '', else_label: '' }, ends: [
      { connection: 'step-in-lane' }, { connection: 'step-flow', node: 'a1', direction: 'in' },
      { connection: 'step-then', node: 'a2' }, { connection: 'step-else', node: 'a2' },
    ] })
  })

  it('AC-12, AC-24: a decision offers an else-if arm, notes, a move to the other lane, and Delete', () => {
    const menu = activityMenuAt({ place: { node: 'd1', kind: 'decision', box: { x: 0, y: 0, width: 9, height: 9 } },
      point: null }, session(diagram()))

    expect(labels(menu.entries)).toEqual(['Add branch (else if)', 'Note on ‘Valid’', 'Note on ‘Valid’, left',
      'Move to lane', 'Delete ‘Valid’…'])
  })
})

describe('deleting on the activity canvas', () => {
  const at = (node: string, kind: string) => ({ node, kind, box: { x: 0, y: 0, width: 9, height: 200 } })

  it('AC-25: a step in a plain chain is deleted at once and said with Undo', () => {
    const entry = activityMenuAt({ place: at('a2', 'action'), point: null }, session(diagram())).entries.at(-1)!

    expect(entry.commands).toEqual([{ op: 'diagram.part.remove', node: 'a2' }])
    expect(entry.tells).toBe('Action ‘Check’ deleted.')
  })

  it('AC-27: a decision whose arms hold steps asks to keep one arm inline or delete them all', () => {
    const entry = activityMenuAt({ place: at('d1', 'decision'), point: null }, session(diagram())).entries.at(-1)!
    const choice = entry.follow && 'choice' in entry.follow ? entry.follow.choice : null

    expect(choice?.options.map((option) => option.label)).toEqual(['Keep the ‘yes’ branch inline',
      'Keep the ‘no’ branch inline', 'Delete the steps of every arm too'])
  })

  it('AC-28: a lane holding steps asks where they move, its neighbour first, and warns when one lane would remain', () => {
    const entry = activityMenuAt({ place: { node: 'sys', kind: 'swimlane', box: { x: 0, y: 0, width: 9, height: 20 } },
      point: null }, session(diagram())).entries.at(-1)!
    const choice = entry.follow && 'choice' in entry.follow ? entry.follow.choice : null
    const option = choice?.options[0]

    expect(choice?.items).toHaveLength(4)
    expect(choice?.question).toContain('Only one lane will remain')
    expect(option && 'values' in option ? option.values.map((value) => value.label) : []).toEqual(['You'])
    expect(choice?.action).toBe('Move 4 steps and delete')
  })
})

describe('several steps together (finding 8)', () => {
  it('AC-22: consecutive steps may be grouped in a partition', () => {
    const menu = activitySelectionMenu(['a1', 'a2'], session(diagram()))

    expect(labels(menu?.entries ?? [])).toEqual(['Group in partition…', 'Make interruptible region…', 'Delete 2 steps'])
    expect(menu?.entries[0].commands[0]).toMatchObject({ kind: 'partition', ends: [
      { connection: 'step-contains', node: 'a1' }, { connection: 'step-contains', node: 'a2' }] })
  })

  it('refuses grouping steps that do not follow one another, and says why on G', () => {
    const menu = activitySelectionMenu(['a1', 'a3'], session(diagram()))

    expect(labels(menu?.entries ?? [])).toEqual(['Delete 2 steps'])
    expect(activityKeyRefusal('g', ['a1', 'a3'], session(diagram()))).toContain('follow one another')
  })
})
