/**
 * Order on the sequence canvas (SQ-7, SQ-16, SQ-27, SQ-29, CC-K5, CC-K8): `Tab` reads heads, then messages, then the
 * rest in time; arrows move along each kind's own axis; `Alt`+arrows reorder, saying where the part goes, and a box
 * never loses, gains or splits a head by a reorder.
 */
import { describe, expect, it } from 'vitest'
import { structureContent } from '../../../../domain/structureOffers'
import { headTo, messageTo, neighbourOf, outOfBox, readingOrder, stepOf } from '../sequenceOrder'
import { LIFELINES, diagram, ends, session } from './sequenceSession'

const boxed = () => session(structureContent({
  lifeline: [...LIFELINES, { id: 'd', label: 'Audit' }],
  message: [{ id: 'm1', label: 'pay' }],
  participant_box: [{ id: 'x', label: 'Backend', first_lifeline_id: 'b', last_lifeline_id: 'c' }],
}, ends('m1', 'a', 'b')))

describe('the sequence canvas order', () => {
  it('reads heads left to right, then messages top to bottom, then the rest in time order (SQ-29)', () => {
    const order = readingOrder(session(diagram({
      note: [{ id: 'n2', text: 'later', lifeline_ids: ['a'], after_message_id: 'm2' }],
      divider: [{ id: 'd1', label: 'Phase', after_message_id: 'm1' }],
    })))

    expect(order).toEqual(['a', 'b', 'c', 'm1', 'm2', 'd1', 'n2'])
  })

  it('moves the focus along a head’s axis with ← → and along a message’s with ↑ ↓ only', () => {
    const now = session(diagram())

    expect(neighbourOf('b', 'ArrowRight', now)).toBe('c')
    expect(neighbourOf('b', 'ArrowLeft', now)).toBe('a')
    expect(neighbourOf('b', 'ArrowDown', now)).toBeNull()
    expect(neighbourOf('m1', 'ArrowDown', now)).toBe('m2')
    expect(neighbourOf('m2', 'ArrowDown', now)).toBeNull()
  })

  it('moves a head one place with Alt+→ and says its new position (SQ-7, CC-K5)', () => {
    const step = stepOf('a', 'ArrowRight', session(diagram()))

    expect(step).toEqual({ commands: [{ op: 'diagram.part.move', node: 'a', at: { index: 1 } }],
      says: 'Shop → position 2 (was 1)' })
  })

  it('moves a message one step in time with Alt+↑, keeping its lifelines, and says before what (SQ-16)', () => {
    const step = stepOf('m2', 'ArrowUp', session(diagram()))

    expect(step).toEqual({ commands: [{ op: 'diagram.part.move', node: 'm2', at: { index: 0 } }],
      says: '‘charge’ → 1 (was 2): before ‘pay’' })
    expect(messageTo(session(diagram()), 'm1', 1)).toMatchObject({ says: '‘pay’ → 2 (was 1): after ‘charge’' })
  })

  it('does nothing at either end of an axis, nor across one', () => {
    expect(stepOf('a', 'ArrowLeft', session(diagram()))).toBeNull()
    expect(stepOf('m1', 'ArrowLeft', session(diagram()))).toBeNull()
  })

  it('refuses to move a head out of the middle of its box, with why (SQ-27, OD-refused-drop)', () => {
    expect(headTo(boxed(), 'b', 3)).toEqual({ refused: 'Bank is in the box Backend; moving it there would split the box' })
    expect(headTo(boxed(), 'd', 2)).toEqual({
      refused: 'Audit would land inside the box Backend; drop it beside the box' })
  })

  it('reorders heads within a box and keeps its edges on its first and last head', () => {
    const step = headTo(boxed(), 'b', 2)

    expect(step).toEqual({ says: 'Bank → position 3 (was 2)', commands: [
      { op: 'diagram.part.move', node: 'b', at: { index: 2 } },
      { op: 'diagram.part.edit', node: 'x', fields: { first_lifeline_id: 'c', last_lifeline_id: 'b' } },
    ] })
  })

  it('steps a head beside a box over the whole box', () => {
    expect(stepOf('a', 'ArrowRight', boxed())).toMatchObject({ says: 'Shop → position 3 (was 1)' })
  })

  it('offers to take a head out of its box, closing the box up behind it (SQ-27)', () => {
    const [entry] = outOfBox(boxed(), 'b')

    expect(entry.label).toBe('Take it out of Backend')
    expect(entry.commands).toEqual([
      { op: 'diagram.part.move', node: 'b', at: { index: 2 } },
      { op: 'diagram.part.edit', node: 'x', fields: { first_lifeline_id: 'c', last_lifeline_id: 'c' } },
    ])
    expect(outOfBox(boxed(), 'a')).toEqual([])
  })
})
