/**
 * What the sequence canvas offers for a selection (SQ-10, SQ-20, SQ-22, SQ-27): consecutive messages may be grouped,
 * neighbouring heads boxed; a gap withholds the entry rather than refusing it (OD-norefuse); `N` on a message opens
 * what may be added after it; `Shift`+`A` where nothing is open says why.
 */
import { describe, expect, it } from 'vitest'
import { structureContent } from '../../../../domain/structureOffers'
import { sequenceKeyRefusal, sequenceNewAt, sequenceSelectionMenu } from '../sequenceSelection'
import { sequenceMenuAt } from '../sequenceMenus'
import { LIFELINES, diagram, ends, session } from './sequenceSession'

const three = () => session(structureContent({ lifeline: LIFELINES,
  message: [{ id: 'm1', label: 'pay' }, { id: 'm2', label: 'charge' }, { id: 'm3', label: 'booked' }] },
[...ends('m1', 'a', 'b'), ...ends('m2', 'b', 'c'), ...ends('m3', 'c', 'b')]))
const labels = (entries: readonly { label: string }[] | undefined) => entries?.map((entry) => entry.label)

describe('the sequence selection menus', () => {
  it('offers consecutive messages Group as each operator, a note over them and deleting them (SQ-22)', () => {
    const menu = sequenceSelectionMenu(['m2', 'm1'], three())

    expect(menu?.heading).toBe('2 messages: pay · charge')
    expect(labels(menu?.entries)).toEqual(['Group as alt', 'Group as opt', 'Group as loop', 'Group as par',
      'Group as break', 'Group as critical', 'Group as group', 'More operators ▸', 'Note over 3 lifelines',
      'Delete 2 messages'])
    expect(menu?.entries[0].commands).toEqual([{ op: 'diagram.part.create', node: 'grouping-1', kind: 'grouping',
      fields: { kind: 'alt', operands: [{ guard: '', start_message_id: 'm1', end_message_id: 'm2' }] } }])
    expect(menu?.entries[0].names).toBe('grouping-1')
  })

  it('withholds Group as from messages with a gap between them (OD-norefuse)', () => {
    expect(labels(sequenceSelectionMenu(['m1', 'm3'], three())?.entries)?.some((one) => one.startsWith('Group as')))
      .toBe(false)
  })

  it('offers neighbouring heads a box, a note and a reference over them, and a counted deletion (SQ-27)', () => {
    const menu = sequenceSelectionMenu(['b', 'c'], session(diagram()))

    expect(labels(menu?.entries)).toEqual(['Box lifelines…', 'Note over 2 lifelines', 'Reference over 2 lifelines…',
      'Delete 2 lifelines…'])
    expect(menu?.entries[0].commands).toEqual([{ op: 'diagram.part.create', node: 'participant_box-1',
      kind: 'participant_box', fields: { label: 'Box', first_lifeline_id: 'b', last_lifeline_id: 'c' } }])
    expect(labels(sequenceSelectionMenu(['a', 'c'], session(diagram()))?.entries)).not.toContain('Box lifelines…')
  })

  it('opens N on a message on what may be added after it, on its sender’s stem (SQ-10)', () => {
    const menu = sequenceNewAt('m1', session(diagram()))

    expect(menu.heading).toBe('New after ‘pay’')
    expect(labels(menu.entries)).toEqual(expect.arrayContaining(['Message from Shop to…', 'Note right of Shop',
      'Divider here', 'Delay here']))
  })

  it('says why Shift+A does nothing where the sender has nothing open (SQ-20)', () => {
    expect(sequenceKeyRefusal('⇧A', ['m1'], session(diagram()))).toBe('Shop has nothing open to close')
    expect(sequenceKeyRefusal('A', ['m1'], session(diagram()))).toBeNull()
  })

  it('names a new lifeline in place when it is created from a menu (SQ-2)', () => {
    const entry = sequenceMenuAt({ place: null, point: null }, session(diagram())).entries[0]

    expect(entry.names).toBe('lifeline-1')
    expect(entry.commands[0]).toMatchObject({ fields: { label: 'Lifeline 1' } })
  })

  it('offers C on a head: a message from it, itself first for a self message (SQ-29)', () => {
    const menu = sequenceMenuAt({ place: { node: 'a', kind: 'lifeline', box: { x: 0, y: 0, width: 1, height: 1 } },
      point: null }, session(diagram()))
    const send = menu.entries.find((entry) => entry.key === 'C')

    expect(send?.label).toBe('Message from Shop to…')
    expect(send?.follow && 'menu' in send.follow ? labels(send.follow.menu.entries) : [])
      .toEqual(['Itself (self message)', 'To Bank', 'To Ledger'])
  })
})
