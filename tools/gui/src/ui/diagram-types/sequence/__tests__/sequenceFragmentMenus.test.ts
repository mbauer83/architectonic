/**
 * A fragment's menu and panel (SQ-23): an operand (else) is added at a message boundary only where the operator
 * takes more than one; the operator changes among those its operand count allows; Ungroup keeps the messages, the
 * deletion takes them; the panel shows the operator and each operand's guard.
 */
import { describe, expect, it } from 'vitest'
import { structureContent } from '../../../../domain/structureOffers'
import { fragmentMenu } from '../sequenceFragmentMenus'
import { sequenceMenuAt } from '../sequenceMenus'
import { sequenceProperties } from '../sequenceSheet'
import { LIFELINES, diagram, ends, session } from './sequenceSession'

const withFragment = (kind: string) => session(structureContent({ lifeline: LIFELINES,
  message: [{ id: 'm1', label: 'pay' }, { id: 'm2', label: 'charge' }],
  grouping: [{ id: 'g', kind, operands: [{ guard: 'ok', start_message_id: 'm1', end_message_id: 'm2' }] }] },
[...ends('m1', 'a', 'b'), ...ends('m2', 'b', 'c')]))
const fragment = (now: ReturnType<typeof session>) => now.content.nodes.find((one) => one.id === 'g')!
const labels = (entries: readonly { label: string }[]) => entries.map((one) => one.label)

describe('a fragment on the sequence canvas', () => {
  it('offers Add operand, Change operator, Ungroup and deleting it with its messages (SQ-23)', () => {
    const now = withFragment('alt')
    const menu = fragmentMenu(now, fragment(now))

    expect(menu.heading).toBe('alt [ok]')
    expect(labels(menu.entries)).toEqual(['Add operand (else) after…', 'Change operator ▸', 'Ungroup',
      'Delete fragment and its 2 messages'])
    const split = menu.entries[0].follow
    expect(split && 'menu' in split ? split.menu.entries[0].commands : []).toEqual([{ op: 'diagram.part.edit',
      node: 'g', fields: { operands: [{ guard: 'ok', start_message_id: 'm1', end_message_id: 'm1' },
        { guard: 'else', start_message_id: 'm2', end_message_id: 'm2' }] } }])
    expect(menu.entries[2].commands).toEqual([{ op: 'diagram.part.remove', node: 'g' }])
    expect(menu.entries[3].commands.map((one) => ('node' in one ? one.node : ''))).toEqual(['g', 'm1', 'm2'])
  })

  it('withholds Add operand on an operator that takes exactly one', () => {
    const now = withFragment('loop')

    expect(labels(fragmentMenu(now, fragment(now)).entries)).not.toContain('Add operand (else) after…')
  })

  it('shows the operator and each operand’s guard with the messages it spans in the panel', () => {
    const sheet = sequenceProperties('g', withFragment('alt'))

    expect(sheet?.heading).toBe('alt [ok]')
    expect(sheet?.fields.map((one) => one.label)).toEqual(['Operator', 'Operand 1 · ‘pay’ – ‘charge’'])
  })
})

describe('a box on the sequence canvas', () => {
  it('opens its own menu on its strip, where it is deleted from (SQ-27)', () => {
    const now = session(diagram({ participant_box: [{ id: 'x', label: 'Front', first_lifeline_id: 'a',
      last_lifeline_id: 'b' }] }))
    const menu = sequenceMenuAt({ place: { node: 'x', kind: 'participant_box', box: { x: 0, y: 0, width: 9,
      height: 9 } }, point: null }, now)

    expect(menu.heading).toBe('Box ‘Front’')
    expect(labels(menu.entries)).toEqual(['Delete box'])
    expect(menu.entries[0].commands).toEqual([{ op: 'diagram.part.remove', node: 'x' }])
  })
})
