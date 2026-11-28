/**
 * References on the sequence canvas (SQ-26, SQ-ref2): "Reference over…" opens the link form with the pointer's
 * lifeline and its neighbours checked, over stored sequence diagrams; what it makes names the diagram it refers to;
 * an existing reference changes what it refers to through the same form; its panel reads Refers to, Covers, After.
 */
import { describe, expect, it } from 'vitest'
import { aroundLifeline, linkOf, referenceEntry, referenceFields, refersToEntry } from '../sequenceReferences'
import { diagram, session } from './sequenceSession'

const withReference = () => session(diagram({ interaction_use: [{ id: 'r', label: 'Settle', refers_to: 'SEQ@9.settle',
  lifeline_ids: ['a', 'b', 'c'], after_message_id: 'm1' }] }))
const reference = (now: ReturnType<typeof session>) => now.content.nodes.find((one) => one.id === 'r')!

describe('references on the sequence canvas', () => {
  it('opens the link form over stored sequence diagrams, the pointer’s lifeline and its neighbours checked', () => {
    const now = session(diagram())
    const entry = referenceEntry(now, 'Reference over…', aroundLifeline(now, 0), { after: 'm1' })
    const form = entry.follow && 'link' in entry.follow ? entry.follow.link : null

    expect(form?.diagramType).toBe('sequence')
    expect(form?.parts.map((one) => [one.label, one.checked])).toEqual([['Shop', true], ['Bank', true],
      ['Ledger', false]])
    expect(form?.make(['a', 'b'], { id: 'SEQ@9.settle', name: 'Settle' })).toEqual([{ op: 'diagram.part.create',
      node: 'interaction_use-1', kind: 'interaction_use', fields: { label: 'Settle', refers_to: 'SEQ@9.settle',
        lifeline_ids: ['a', 'b'], after_message_id: 'm1' } }])
  })

  it('opens the diagram a reference refers to, and nothing where it refers to none (OD-ref)', () => {
    const now = withReference()

    expect(linkOf(reference(now))).toEqual({ id: 'SEQ@9.settle', name: 'Settle' })
    expect(linkOf(now.content.nodes.find((one) => one.id === 'a')!)).toBeNull()
  })

  it('changes what an existing reference refers to through the same form, filled in', () => {
    const now = withReference()
    const entry = refersToEntry(now, reference(now))
    const form = entry.follow && 'link' in entry.follow ? entry.follow.link : null

    expect(form?.current).toEqual({ id: 'SEQ@9.settle', name: 'Settle' })
    expect(form?.parts.every((one) => one.checked)).toBe(true)
    expect(form?.make(['b'], { id: 'SEQ@8.pay', name: 'Pay' })).toEqual([{ op: 'diagram.part.edit', node: 'r',
      fields: { label: 'Pay', refers_to: 'SEQ@8.pay', lifeline_ids: ['b'] } }])
  })

  it('reads Refers to, Covers and After in its panel (SQ-ref2)', () => {
    const now = withReference()

    expect(referenceFields(now, reference(now)).map((one) => [one.label, 'value' in one ? one.value : '']))
      .toEqual([['Refers to', 'Settle'], ['Covers', 'Shop … Ledger (3)'], ['After', '1 · pay']])
  })

  it('says in its panel that the diagram it refers to is new, created at Save (SQ-26)', () => {
    const now = session(diagram({ interaction_use: [{ id: 'r', label: 'Refund', refers_to: 'new-sequence-diagram-1',
      lifeline_ids: ['a'] }] }))

    expect(referenceFields(now, reference(now))[0]).toMatchObject({ label: 'Refers to',
      value: 'Refund (new — created at Save)' })
  })
})
