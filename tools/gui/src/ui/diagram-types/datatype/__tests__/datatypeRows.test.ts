/**
 * A card's rows as parts (DT-11, DT-16, DT-27): what is said on arriving at one, the arrows among them, a row moved one
 * place (said as the tag says it), the menu for several rows of one card, and a row's own menu and sheet.
 */
import { describe, expect, it } from 'vitest'
import { datatypeCanvas } from '../datatypeCanvas'
import { CLASSIFIERS, diagram, session } from './datatypeSession'

const connection = { id: 'con', label: 'Connection', classifier_kind: 'class', identity: ['s'], attributes: [
  { id: 's', name: 'source_id' }, { id: 't', name: 'target_id' }, { id: 'k', name: 'conn_type',
    type: { kind: 'primitive', name: 'String' } }, { id: 'p', name: 'path' }, { id: 'v', name: 'version' }] }
const now = () => session(diagram({ classifier: [...CLASSIFIERS, connection] }))
const labels = (menu: { entries: readonly { label: string }[] } | null) => menu?.entries.map((one) => one.label)

describe('a card\'s rows (DT-27)', () => {
  it('are gone into with what is said of each, walked with the arrows, and left back to the card', () => {
    const parts = datatypeCanvas.inside?.('con', now()) ?? []

    expect(parts.map((one) => one.id)).toEqual(['con::s', 'con::t', 'con::k', 'con::p', 'con::v'])
    expect(parts[2].says).toBe('In Connection, field 3 of 5: conn_type : String')
    expect(datatypeCanvas.neighbour('con::s', 'ArrowDown', now())).toBe('con::t')
    expect(datatypeCanvas.neighbour('con::s', 'ArrowUp', now())).toBeNull()
    expect(datatypeCanvas.outside?.('con::t', now())).toBe('con')
    expect(datatypeCanvas.outside?.('con', now())).toBeNull()
    expect(datatypeCanvas.inside?.('id', now())).toEqual([])
  })

  it('moves a row one place with Alt+arrows, said as its tag says it (DT-11)', () => {
    expect(datatypeCanvas.step('con::v', 'ArrowUp', now())).toEqual({ says: 'version → 4th (was 5th)', commands: [
      { op: 'diagram.subpart.move', node: 'con', collection: 'attributes', part: 'v', to_index: 3 }] })
    expect(datatypeCanvas.step('con::t', 'ArrowUp', now())).toMatchObject({ says: 'target_id → 1st (was 2nd)' })
    expect(datatypeCanvas.step('con::s', 'ArrowUp', now())).toEqual({ refused: 'source_id is already the first field' })
  })

  it('offers its card\'s menu after it, N a field right after it, and a sheet of its own', () => {
    const menu = datatypeCanvas.menuAt({ place: { node: 'con::t', kind: 'row', box: { x: 0, y: 0, width: 1,
      height: 1 } }, point: null }, now())

    expect(menu.heading).toBe('Inside Connection, after ‘target_id’')
    expect(labels(menu)?.slice(0, 2)).toEqual(['Field here', 'Make target_id the identity'])
    expect(datatypeCanvas.newAt('con::t', now()).heading).toBe('New in Connection')
    expect(datatypeCanvas.properties('con::k', now())?.fields.map((one) => [one.label, one.value])).toEqual([
      ['Name', 'conn_type'], ['Type', 'String'], ['Multiplicity', '']])
  })
})

describe('several rows of one card (DT-16)', () => {
  it('are made the identity together, keyed, moved and deleted together', () => {
    const menu = datatypeCanvas.selectionMenu(['con::p', 'con::t'], now())

    expect(menu?.heading).toBe('2 fields of Connection')
    expect(labels(menu)).toEqual(['Make identity (replaces source_id)', 'Add a unique key', 'Move up',
      'Move down', 'Delete 2 fields'])
    expect(menu?.entries[0].commands).toEqual([{ op: 'diagram.part.edit', node: 'con', fields: { identity: ['t', 'p'] } }])
    expect(menu?.entries[2].commands).toEqual([
      { op: 'diagram.subpart.move', node: 'con', collection: 'attributes', part: 't', to_index: 0 },
      { op: 'diagram.subpart.move', node: 'con', collection: 'attributes', part: 'p', to_index: 2 }])
  })

  it('leaves the key with one step and removes both fields, the emptied key with them', () => {
    const remove = datatypeCanvas.selectionMenu(['con::s', 'con::t'], now())?.entries.at(-1)

    expect(remove?.commands).toEqual([
      { op: 'diagram.part.edit', node: 'con', fields: { identity: null, unique_keys: [] } },
      { op: 'diagram.subpart.remove', node: 'con', collection: 'attributes', part: 's' },
      { op: 'diagram.subpart.remove', node: 'con', collection: 'attributes', part: 't' }])
    expect(remove?.tells).toBe('2 fields deleted.')
  })

  it('is not offered for rows of two cards, which fall to the cards\' own selection menu', () => {
    expect(datatypeCanvas.selectionMenu(['con::s', 'art::a1'], now())?.heading).toBe('2 selected')
  })
})
