/**
 * What the sequence canvas offers at each place (SQ-1, SQ-3 – SQ-6, SQ-11, SQ-28), from the structure the catalogue
 * serves (`tests/fixtures/structure_offers.json`, held to the domain by the server's own test).
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { Schema } from 'effect'
import { describe, expect, it } from 'vitest'
import type { InsertionPoint } from '../../../../domain/canvasPicture'
import { type Chooser, chooserGroups, initialChoice } from '../../../../domain/canvasMenu'
import { DiagramStructureSchema } from '../../../../domain/schemas/diagramStructure'
import { type StructureContent, structureContent } from '../../../../domain/structureOffers'
import type { CanvasSession } from '../../../lib/structureCanvases'
import { sequenceMenuAt } from '../sequenceMenus'

const { types } = JSON.parse(readFileSync(fileURLToPath(
  new URL('../../../../../../../tests/fixtures/structure_offers.json', import.meta.url)), 'utf-8')) as {
  types: Record<string, { structure: unknown }>
}
const structure = Schema.decodeUnknownSync(DiagramStructureSchema)(types['sequence'].structure)

const LIFELINES = [{ id: 'a', label: 'Shop' }, { id: 'b', label: 'Bank' }, { id: 'c', label: 'Ledger' }]
const ends = (message: string, from: string, to: string) => [
  { id: `${message}f`, conn_type: 'seq-from', source: message, target: from },
  { id: `${message}t`, conn_type: 'seq-to', source: message, target: to },
]
const diagram = (): StructureContent => structureContent(
  { lifeline: LIFELINES, message: [{ id: 'm1', label: 'pay' }, { id: 'm2', label: 'charge' }] },
  [...ends('m1', 'a', 'b'), ...ends('m2', 'b', 'c')])

const session = (content: StructureContent): CanvasSession => {
  let next = 0
  return { content, structure, findings: [], mint: (kind) => `${kind}-${++next}`,
    declared: () => ({ properties: [], represents: [] }), isNewDiagram: () => false, primitives: [], labelOf: (kind) =>
    ({ lifeline: 'Lifeline', interaction_use: 'Reference', divider: 'Divider', delay: 'Delay' })[kind] ?? kind }
}
const stem = (container: string, after: string | null): InsertionPoint => ({ id: 's', x: 0, y: 0, container,
  at: after ? { after } : { index: 0 }, heading: container })
const labels = (entries: readonly { label: string }[]) => entries.map((entry) => entry.label)

describe('the sequence canvas menus', () => {
  it('offers only a lifeline or an actor on an empty diagram (SQ-1)', () => {
    const menu = sequenceMenuAt({ place: null, point: null }, session(structureContent({}, [])))

    expect(labels(menu.entries)).toEqual(['Lifeline here', 'Actor here'])
  })

  it('offers on one lifeline its self, lost and found messages and a lifeline with a message to it (SQ-3)', () => {
    const one = structureContent({ lifeline: [LIFELINES[0]] }, [])
    const menu = sequenceMenuAt({ place: null, point: stem('a', null) }, session(one))

    expect(labels(menu.entries)).toEqual(expect.arrayContaining(['Self message', 'Lost message', 'Found message',
      'Note right of Shop', 'Reference over…', 'Lifeline to the right of Shop',
      'Lifeline to the right, with a message to it']))
    expect(labels(menu.entries)).not.toContain('Message from Shop to…')
    const compound = menu.entries.find((entry) => entry.label.endsWith('with a message to it'))
    expect(compound?.commands.map((command) => command.op)).toEqual(['diagram.part.create', 'diagram.part.create'])
  })

  it('offers on a stem between two messages a message to another lifeline, a divider and a delay (SQ-5)', () => {
    const menu = sequenceMenuAt({ place: null, point: stem('b', 'm1') }, session(diagram()))

    expect(labels(menu.entries)).toEqual(expect.arrayContaining(['Message from Bank to…', 'Self message',
      'Note right of Bank', 'Divider here', 'Delay here', 'Lifeline to the right of Bank']))
    const to = menu.entries.find((entry) => entry.label === 'Message from Bank to…')?.follow
    expect(to && 'menu' in to ? labels(to.menu.entries) : []).toEqual(['To Shop', 'To Ledger'])
  })

  it('offers on a stem a note over lifelines the author chooses, the stem’s own checked (SQ-25)', () => {
    const menu = sequenceMenuAt({ place: null, point: stem('b', 'm1') }, session(diagram()))
    const names = labels(menu.entries)
    expect(names.indexOf('Note over…')).toBe(names.indexOf('Note left of Bank') + 1)

    const follow = menu.entries.find((entry) => entry.label === 'Note over…')?.follow
    const choice = follow && 'cover' in follow ? follow.cover : null
    expect(choice?.parts.map((part) => [part.label, part.checked]))
      .toEqual([['Shop', false], ['Bank', true], ['Ledger', false]])
    expect(choice?.make(['b', 'c'])).toMatchObject([{ op: 'diagram.part.create', kind: 'note',
      fields: { text: 'Note', placement: 'over', lifeline_ids: ['b', 'c'], after_message_id: 'm1' } }])
  })

  it('places a new lifeline between two heads at that position (SQ-6)', () => {
    const point: InsertionPoint = { id: 'g', x: 0, y: 0, container: null, at: { index: 1 }, heading: 'Between' }
    const menu = sequenceMenuAt({ place: null, point }, session(diagram()))

    expect(labels(menu.entries)).toEqual(['Lifeline here (position 2 of 4)', 'Actor here', 'Database here'])
    expect(menu.entries[0].commands[0]).toMatchObject({ op: 'diagram.part.create', kind: 'lifeline', at: { index: 1 } })
  })

  it('offers on a message its activation, its sort, a fragment, a note and its deletion (SQ-4)', () => {
    const place = { node: 'm1', kind: 'message', box: { x: 0, y: 0, width: 1, height: 1 } }
    const menu = sequenceMenuAt({ place, point: null }, session(diagram()))

    expect(menu.heading).toBe('Message 1 ‘pay’')
    expect(labels(menu.entries)).toEqual(['Activate Bank', 'Change sort ▸', 'Group as…', 'Note over Shop, Bank',
      'New message after this…', 'Delete message'])
    expect(menu.entries.at(-1)?.danger).toBe(true)
  })

  it('offers on a destroy with messages after it to move the destroy last, the alternative to SQ-13', () => {
    const content = structureContent({ lifeline: LIFELINES, message: [{ id: 'm1', label: 'end', arrow: 'destroy' },
      { id: 'm2', label: 'charge' }] }, [...ends('m1', 'a', 'c'), ...ends('m2', 'a', 'b')])
    const place = { node: 'm1', kind: 'message', box: { x: 0, y: 0, width: 1, height: 1 } }
    const later = sequenceMenuAt({ place, point: null }, session(content)).entries
      .find((entry) => entry.label === 'Move the destroy later')

    expect(later?.commands).toEqual([{ op: 'diagram.part.move', node: 'm1', at: { index: 1 } }])
  })

  it('counts the messages that go with a deleted lifeline before deleting it (SQ-28)', () => {
    const place = { node: 'b', kind: 'lifeline', box: { x: 0, y: 0, width: 1, height: 1 } }
    const remove = sequenceMenuAt({ place, point: null }, session(diagram())).entries.at(-1)?.follow

    expect(remove && 'confirm' in remove ? remove.confirm : null).toMatchObject({
      lead: '2 messages go with it — a message cannot have a missing end:',
      items: ['1. Shop → Bank ‘pay’', '2. Bank → Ledger ‘charge’'],
      action: 'Delete lifeline and 2 messages',
    })
  })
})

const chooserTo = (from: string, to: string, after: string): Chooser => {
  const menu = sequenceMenuAt({ place: null, point: stem(from, after) }, session(diagram()))
  const targets = menu.entries.find((entry) => entry.label.startsWith('Message from'))?.follow
  const target = targets && 'menu' in targets ? targets.menu.entries.find((entry) => entry.label === `To ${to}`) : null
  const chooser = target?.follow
  if (!chooser || !('chooser' in chooser)) throw new Error('no chooser')
  return chooser.chooser
}

describe('the sort chooser (SQ-11, OD-chooser)', () => {
  it('refuses a create where the receiver already appears, and preselects a reply to a waiting call', () => {
    const chooser = chooserTo('b', 'Shop', 'm2')
    const { permitted, refused } = chooserGroups(chooser)

    expect(chooser.title).toBe('Bank → Shop · message 3 of 3')
    expect(refused.map((one) => one.label)).toEqual(['Create', 'Return'])
    expect(permitted.map((one) => one.label)).toEqual(['Synchronous call', 'Asynchronous', 'Reply', 'Destroy'])
    expect(initialChoice(chooser)?.label).toBe('Reply')
  })

  it('advises a reply that answers no earlier call, without refusing it (SQ-12)', () => {
    const reply = chooserGroups(chooserTo('a', 'Ledger', 'm2')).permitted.find((one) => one.label === 'Reply')

    expect(reply?.advice).toContain('A450')
    expect(reply?.refused).toBeNull()
  })
})
