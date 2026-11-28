/**
 * The sequence canvas's Properties panel and naming in place (SQ-2, SQ-8, SQ-20, SQ-21, SQ-23): a lifeline's Name,
 * Kind and Represents; a message's ends, sort and activation flags in words, unavailable with why; a new lifeline
 * named with its kinds listed; a fragment's guard typed in place.
 */
import { describe, expect, it } from 'vitest'
import { structureContent } from '../../../../domain/structureOffers'
import type { PropertyField } from '../../../../domain/canvasProperties'
import { sequenceNaming, sequenceProperties } from '../sequenceSheet'
import { KINDS, diagram, ends, session } from './sequenceSession'

const field = (fields: readonly PropertyField[] | undefined, key: string) => fields?.find((one) => one.key === key)

describe('the sequence Properties panel', () => {
  it('shows a lifeline’s Name, Kind and Represents under its name and kind tag (SQ-8)', () => {
    const sheet = sequenceProperties('a', session(diagram()))

    expect(sheet?.heading).toBe('Shop')
    expect(sheet?.kind).toBe('lifeline')
    expect(sheet?.fields.map((one) => one.label)).toEqual(['Name', 'Kind', 'Represents'])
    expect(field(sheet?.fields, 'participant_type')).toMatchObject({ control: 'choice', value: 'participant' })
    expect(field(sheet?.fields, 'entity_id')).toMatchObject({ control: 'binding', accepts: ['role', 'business-actor'] })
  })

  it('edits a lifeline’s kind and its name as one part command each', () => {
    const sheet = sequenceProperties('a', session(diagram()))
    const kind = field(sheet?.fields, 'participant_type')
    const name = field(sheet?.fields, 'label')

    expect(kind?.control === 'choice' && kind.choices.find((one) => one.value === 'actor')?.commands)
      .toEqual([{ op: 'diagram.part.edit', node: 'a', fields: { participant_type: 'actor' } }])
    expect(name?.control === 'text' && name.edit('Store'))
      .toEqual([{ op: 'diagram.part.edit', node: 'a', fields: { label: 'Store' } }])
  })

  it('names a message’s activation flags by the lifelines they act on, and says why one cannot be set (SQ-20)', () => {
    const sheet = sequenceProperties('m1', session(diagram()))

    expect(field(sheet?.fields, 'activate_target')).toMatchObject({ label: 'activate Bank', unavailable: null })
    expect(field(sheet?.fields, 'deactivate_source')).toMatchObject({ label: 'close Shop’s activation',
      unavailable: 'Shop has no open activation here' })
  })

  it('lets a message close its sender’s activation where one is open', () => {
    const open = structureContent({ lifeline: [{ id: 'a', label: 'Shop' }, { id: 'b', label: 'Bank' }],
      message: [{ id: 'm1', label: 'pay', activate_target: true }, { id: 'm2', label: 'paid', arrow: 'reply' }] },
    [...ends('m1', 'a', 'b'), ...ends('m2', 'b', 'a')])
    const close = field(sequenceProperties('m2', session(open))?.fields, 'deactivate_source')

    expect(close).toMatchObject({ unavailable: null })
    expect(close?.control === 'check' && close.edit(true))
      .toEqual([{ op: 'diagram.part.edit', node: 'm2', fields: { deactivate_source: true } }])
  })

  it('lists the sorts a message may change to, and a return only where the sender has something open (SQ-21)', () => {
    const sorts = field(sequenceProperties('m1', session(diagram()))?.fields, 'arrow')

    expect(sorts?.control === 'choice' && sorts.choices.map((one) => one.value))
      .toEqual(['sync', 'async', 'reply', 'create'])
  })

  it('makes a message a return by dropping its ends, as the declaration bounds a return', () => {
    const open = structureContent({ lifeline: [{ id: 'a', label: 'Shop' }, { id: 'b', label: 'Bank' }],
      message: [{ id: 'm1', label: 'pay', activate_target: true }, { id: 'm2', label: 'paid', arrow: 'reply' }] },
    [...ends('m1', 'a', 'b'), ...ends('m2', 'b', 'a')])
    const sorts = field(sequenceProperties('m2', session(open))?.fields, 'arrow')
    const toReturn = sorts?.control === 'choice' ? sorts.choices.find((one) => one.value === 'return') : undefined

    expect(toReturn?.commands).toEqual([
      { op: 'diagram.part.edit', node: 'm2', fields: { arrow: 'return' } },
      { op: 'diagram.part.disconnect', link: 'm2f' }, { op: 'diagram.part.disconnect', link: 'm2t' },
    ])
  })
})

describe('naming in place', () => {
  it('names a lifeline with its kinds listed under the name (SQ-2)', () => {
    const naming = sequenceNaming('a', session(diagram()))

    expect(naming).toMatchObject({ node: 'a', value: 'Shop', choice: { values: KINDS, current: 'participant' } })
    expect(naming?.edit('Store', 'database')).toEqual([{ op: 'diagram.part.edit', node: 'a',
      fields: { label: 'Store', participant_type: 'database' } }])
    expect(naming?.edit('Shop', 'participant')).toEqual([])
  })

  it('names a box by its label, as a lifeline is named (SQ-27)', () => {
    const naming = sequenceNaming('x', session(diagram({ participant_box: [{ id: 'x', label: 'Box',
      first_lifeline_id: 'a', last_lifeline_id: 'b' }] })))

    expect(naming).toMatchObject({ node: 'x', value: 'Box', choice: null })
    expect(naming?.edit('Payments', null)).toEqual([{ op: 'diagram.part.edit', node: 'x', fields: { label: 'Payments' } }])
  })

  it('names a fragment by the guard of its first operand (SQ-23)', () => {
    const naming = sequenceNaming('g', session(diagram({ grouping: [{ id: 'g', kind: 'alt',
      operands: [{ guard: '', start_message_id: 'm1', end_message_id: 'm1' }] }] })))

    expect(naming?.edit('paid', null)).toEqual([{ op: 'diagram.part.edit', node: 'g',
      fields: { operands: [{ guard: 'paid', start_message_id: 'm1', end_message_id: 'm1' }] } }])
  })
})
