/**
 * The drags at an edge of something drawn on the sequence canvas (SQ-19, SQ-23, SQ-24): an activation bar's foot
 * snaps to a later message its lifeline sends ("close here"), refused anywhere else; a fragment's top or bottom
 * edge snaps to a message boundary, refused where it would cross another fragment or end before it starts. Over a
 * picture read as heads at x 100, 300 and 500 and messages at y 120, 160 and 200.
 */
import { describe, expect, it } from 'vitest'
import type { PictureReading, PicturePlace } from '../../../../domain/canvasPicture'
import { structureContent } from '../../../../domain/structureOffers'
import type { CanvasWhere, GestureAt } from '../../../lib/structureCanvases'
import { sequencePressAt } from '../sequenceGestures'
import { LIFELINES, ends, session } from './sequenceSession'

const head = (node: string, x: number): PicturePlace[] => [
  { node, kind: 'lifeline', box: { x: x - 40, y: 20, width: 80, height: 30 } },
  { node, kind: 'lifeline', box: { x: x - 8, y: 50, width: 16, height: 200 } },
]
const messages: PicturePlace[] = [
  { node: 'm1', kind: 'message', box: { x: 100, y: 105, width: 200, height: 15 } },
  { node: 'm2', kind: 'message', box: { x: 300, y: 145, width: 200, height: 15 } },
  { node: 'm3', kind: 'message', box: { x: 100, y: 185, width: 200, height: 15 } },
]
const reading = (fragments: PicturePlace[] = []): PictureReading =>
  ({ points: [], places: [...head('a', 100), ...head('b', 300), ...head('c', 500), ...messages, ...fragments] })

/** Shop → Bank ‘pay’ (activates Bank), Bank → Ledger ‘charge’ (closes it), Bank → Shop ‘back’. */
const activated = (extra: Readonly<Record<string, readonly unknown[]>> = {}) => session(structureContent({
  lifeline: LIFELINES, ...extra, message: [{ id: 'm1', label: 'pay', activate_target: true },
    { id: 'm2', label: 'charge', deactivate_source: true }, { id: 'm3', label: 'back', arrow: 'reply' }] },
[...ends('m1', 'a', 'b'), ...ends('m2', 'b', 'c'), ...ends('m3', 'b', 'a')]))

const nowhere: CanvasWhere = { place: null, point: null }
const press = (read: PictureReading, x: number, y: number, held = activated()) => {
  const place = read.places.filter((one) => x >= one.box.x && x <= one.box.x + one.box.width && y >= one.box.y
    && y <= one.box.y + one.box.height).sort((p, q) => p.box.width * p.box.height - q.box.width * q.box.height)[0]
  return sequencePressAt({ place: place ?? null, point: null }, { x, y }, read, held)
}
const over = (gesture: ReturnType<typeof sequencePressAt>, x: number, y: number): GestureAt | null =>
  gesture?.over(nowhere, { x, y }) ?? null
const says = (meant: GestureAt | null) => (meant && 'says' in meant ? meant.says : meant?.refused)
const released = (meant: GestureAt | null) =>
  (meant && 'says' in meant && 'commands' in meant.release ? meant.release.commands : null)

describe('dragging an activation bar’s foot (SQ-19)', () => {
  it('snaps to a later message the lifeline sends, moving the close there', () => {
    const meant = over(press(reading(), 300, 160), 302, 196)

    expect(says(meant)).toBe('close here: Bank sends ‘back’')
    expect(released(meant)).toEqual([
      { op: 'diagram.part.edit', node: 'm2', fields: { deactivate_source: null } },
      { op: 'diagram.part.edit', node: 'm3', fields: { deactivate_source: true } }])
    expect(meant?.marks.some((mark) => mark.tone === 'target')).toBe(true)
  })

  it('refuses any other place, saying where an activation closes', () => {
    expect(over(press(reading(), 300, 160), 302, 118))
      .toMatchObject({ refused: 'an activation of Bank closes on a message Bank sends' })
  })
})

describe('dragging a fragment’s edge (SQ-23, SQ-24)', () => {
  const loop = { id: 'g', kind: 'loop', operands: [{ guard: '', start_message_id: 'm2', end_message_id: 'm3' }] }
  const frame: PicturePlace = { node: 'g', kind: 'grouping', box: { x: 280, y: 135, width: 260, height: 75 } }

  it('snaps its bottom edge to a message boundary, keeping the operand', () => {
    const meant = over(press(reading([frame]), 400, 210, activated({ grouping: [loop] })), 400, 178)

    expect(says(meant)).toBe('loop → ‘charge’ – ‘charge’')
    expect(released(meant)).toEqual([{ op: 'diagram.part.edit', node: 'g', fields: { operands: [
      { guard: '', start_message_id: 'm2', end_message_id: 'm2' }] } }])
  })

  it('refuses an edge dragged across another fragment, with why (OD-refused-drop)', () => {
    const opt = { id: 'o', kind: 'opt', operands: [{ guard: '', start_message_id: 'm1', end_message_id: 'm2' }] }
    const late = { ...loop, operands: [{ guard: '', start_message_id: 'm3', end_message_id: 'm3' }] }
    const frames: PicturePlace[] = [{ node: 'o', kind: 'grouping', box: { x: 80, y: 95, width: 440, height: 75 } },
      { node: 'g', kind: 'grouping', box: { x: 80, y: 178, width: 240, height: 30 } }]
    const meant = over(press(reading(frames), 200, 178, activated({ grouping: [opt, late] })), 200, 140)

    expect(meant).toMatchObject({ refused: 'the opt and the loop would cross: fragments nest or stay apart' })
  })
})

describe('the cursor over an edge that drags (owner, 2026-11-27: information scent)', () => {
  const loop = { id: 'g', kind: 'loop', operands: [{ guard: '', start_message_id: 'm2', end_message_id: 'm3' }] }
  const frame: PicturePlace = { node: 'g', kind: 'grouping', box: { x: 280, y: 135, width: 260, height: 75 } }

  it('is the up-and-down resize cursor at a bar’s foot and at a fragment’s top and bottom edge', () => {
    const held = activated({ grouping: [loop] })

    expect(press(reading(), 300, 160)?.cursor).toBe('ns-resize')
    expect(press(reading([frame]), 400, 135, held)?.cursor).toBe('ns-resize')
    expect(press(reading([frame]), 400, 210, held)?.cursor).toBe('ns-resize')
  })

  it('is left alone over what drags without resizing: a message', () => {
    expect(press(reading(), 200, 112)?.cursor).toBeUndefined()
  })
})
