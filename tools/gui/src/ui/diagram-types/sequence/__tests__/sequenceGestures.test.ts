/**
 * The drags of the sequence canvas (SQ-7, SQ-9, SQ-11, SQ-14 – SQ-17): over a picture read as heads at x 100, 300 and
 * 500 and messages at y 120 and 160, a head reorders, a stem draws a message at its height (to another lifeline
 * through the sort chooser, to itself, lost in the paper), the paper draws a found one, a message moves in time —
 * each saying where, or refused with why.
 */
import { describe, expect, it } from 'vitest'
import type { PictureReading } from '../../../../domain/canvasPicture'
import type { CanvasWhere, GestureAt } from '../../../lib/structureCanvases'
import { sequencePressAt } from '../sequenceGestures'
import { structureContent } from '../../../../domain/structureOffers'
import { LIFELINES, diagram, ends, session } from './sequenceSession'

const head = (node: string, x: number) => [
  { node, kind: 'lifeline', box: { x: x - 40, y: 20, width: 80, height: 30 } },
  { node, kind: 'lifeline', box: { x: x - 8, y: 50, width: 16, height: 200 } },
]
const reading: PictureReading = { points: [], places: [...head('a', 100), ...head('b', 300), ...head('c', 500),
  { node: 'm1', kind: 'message', box: { x: 100, y: 105, width: 200, height: 15 } },
  { node: 'm2', kind: 'message', box: { x: 300, y: 145, width: 200, height: 15 } }] }
const at = (node: string | null, part = 0): CanvasWhere => ({
  place: node ? reading.places.filter((one) => one.node === node)[part] : null, point: null })
const over = (gesture: ReturnType<typeof sequencePressAt>, x: number, y: number): GestureAt | null =>
  gesture?.over({ place: null, point: null }, { x, y }) ?? null
const says = (meant: GestureAt | null) => (meant && 'says' in meant ? meant.says : meant?.refused)

describe('the sequence canvas drags', () => {
  it('reorders a head dragged sideways, its slot marked between the heads (SQ-7)', () => {
    const meant = over(sequencePressAt(at('a'), { x: 100, y: 30 }, reading, session(diagram())), 450, 30)

    expect(says(meant)).toBe('Shop → position 2 (was 1)')
    expect(meant && 'says' in meant ? meant.release : null)
      .toEqual({ commands: [{ op: 'diagram.part.move', node: 'a', at: { index: 1 } }] })
    expect(meant?.marks.some((mark) => mark.tone === 'slot')).toBe(true)
  })

  it('draws a message from a stem to another at its height, through the sort chooser (SQ-9, SQ-11)', () => {
    const meant = over(sequencePressAt(at('a', 1), { x: 100, y: 140 }, reading, session(diagram())), 500, 140)

    expect(says(meant)).toBe('new message 2 of 3 — after ‘pay’')
    expect(meant && 'says' in meant && 'follow' in meant.release && 'chooser' in meant.release.follow
      ? meant.release.follow.chooser.title : null).toBe('Shop → Ledger · message 2 of 3')
    expect(meant?.marks.map((mark) => mark.tone)).toEqual(['ghost', 'target'])
  })

  it('draws a self message back onto its own stem (SQ-14)', () => {
    const meant = over(sequencePressAt(at('b', 1), { x: 300, y: 80 }, reading, session(diagram())), 305, 200)

    expect(says(meant)).toBe('self message 3 of 3 — after ‘charge’ — Bank to itself')
    expect(meant && 'says' in meant && 'commands' in meant.release ? meant.release.commands[0] : null)
      .toMatchObject({ op: 'diagram.part.create', kind: 'message', fields: { arrow: 'self' }, at: { index: 2 } })
  })

  it('offers only a lost message and Cancel for a drop in the paper beyond the outer lifelines (SQ-15)', () => {
    const meant = over(sequencePressAt(at('c', 1), { x: 500, y: 200 }, reading, session(diagram())), 640, 200)

    expect(says(meant)).toBe('lost message 3 of 3 — after ‘charge’ — from Ledger')
    expect(meant && 'says' in meant && 'follow' in meant.release && 'menu' in meant.release.follow
      ? meant.release.follow.menu.entries.map((entry) => entry.label) : []).toEqual(['Lost message from Ledger', 'Cancel'])
    expect(meant?.marks.filter((mark) => mark.tone === 'zone')).toHaveLength(2)
  })

  it('draws a found message from the paper onto a stem, and says where it must go otherwise (SQ-15)', () => {
    const gesture = sequencePressAt(at(null), { x: 20, y: 90 }, reading, session(diagram()))

    expect(says(over(gesture, 300, 90))).toBe('found message 1 of 3 — first — to Bank')
    expect(says(over(gesture, 20, 100))).toBe('a found message goes onto the lifeline that receives it')
  })

  it('moves a message up in time, keeping its lifelines (SQ-16)', () => {
    const meant = over(sequencePressAt(at('m2'), { x: 400, y: 155 }, reading, session(diagram())), 400, 90)

    expect(says(meant)).toBe('‘charge’ → 1 (was 2): before ‘pay’')
  })

  it('refuses a move that would break a fragment’s span, with why (SQ-17, OD-refused-drop)', () => {
    const looped = session(diagram({ grouping: [{ id: 'g', kind: 'loop',
      operands: [{ guard: '', start_message_id: 'm1', end_message_id: 'm2' }] }] }))
    const meant = over(sequencePressAt(at('m1'), { x: 200, y: 115 }, reading, looped), 200, 220)

    expect(meant).toMatchObject({ refused: 'the loop would end before it starts: drag its edge instead' })
  })

  it('refuses, while it is drawn, a message onto a lifeline destroyed above, with why (SQ-13, OD-refused-drop)', () => {
    const destroyed = session(structureContent({ lifeline: LIFELINES,
      message: [{ id: 'm1', label: 'pay' }, { id: 'm2', label: 'close', arrow: 'destroy' }] },
    [...ends('m1', 'a', 'b'), ...ends('m2', 'b', 'c')]))
    const gesture = sequencePressAt(at('a', 1), { x: 100, y: 90 }, reading, destroyed)

    expect(over(gesture, 500, 200)).toMatchObject({ refused: 'Ledger is destroyed above; nothing follows a destroy' })
    expect(says(over(gesture, 500, 140))).toBe('new message 2 of 3 — after ‘pay’')
  })
})
