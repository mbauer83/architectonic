/**
 * Activations on the sequence canvas (SQ-18, SQ-28): deleting a message that opens one counts first what changes —
 * the activation goes, the close flag of the message that closed it is cleared, a fragment it bounded moves inward —
 * while a message whose deletion changes nothing else goes at once; an activation left open is tagged at its
 * lifeline's end.
 */
import { describe, expect, it } from 'vitest'
import type { PictureReading } from '../../../../domain/canvasPicture'
import { structureContent } from '../../../../domain/structureOffers'
import { closingOf, messageDeletion, openNotices } from '../sequenceActivations'
import { LIFELINES, ends, session } from './sequenceSession'

const activated = (closed: boolean) => session(structureContent({ lifeline: LIFELINES,
  message: [{ id: 'm1', label: 'verify', activate_target: true }, { id: 'm2', label: 'store' },
    { id: 'm3', label: 'valid', arrow: 'reply', ...(closed ? { deactivate_source: true } : {}) }],
  grouping: [{ id: 'g', kind: 'alt', operands: [{ guard: 'ok', start_message_id: 'm1', end_message_id: 'm3' }] }] },
[...ends('m1', 'a', 'b'), ...ends('m2', 'b', 'c'), ...ends('m3', 'b', 'a')]))
const node = (now: ReturnType<typeof session>, id: string) => now.content.nodes.find((one) => one.id === id)!

describe('activations on the sequence canvas', () => {
  it('finds the message that closes the activation one opens, innermost first', () => {
    const now = activated(true)

    expect(closingOf(now.content, node(now, 'm1'))?.id).toBe('m3')
    expect(closingOf(now.content, node(now, 'm2'))).toBeNull()
  })

  it('counts what deleting a message that opens an activation changes, and clears the close it leaves (SQ-28)', () => {
    const now = activated(true)
    const entry = messageDeletion(now, node(now, 'm1'))
    const confirm = entry.follow && 'confirm' in entry.follow ? entry.follow.confirm : null

    expect(confirm?.title).toBe('Delete message ‘verify’?')
    expect(confirm?.items).toEqual([
      'The activation of Bank it opens goes; ‘valid’ no longer closes anything, so its close flag is cleared.',
      'alt [ok] now starts at ‘store’.',
    ])
    expect(confirm?.commands).toEqual([{ op: 'diagram.part.remove', node: 'm1' },
      { op: 'diagram.part.edit', node: 'm3', fields: { deactivate_source: null } }])
  })

  it('deletes at once a message whose going changes nothing else', () => {
    const now = activated(false)
    const entry = messageDeletion(now, node(now, 'm2'))

    expect(entry.follow).toBeUndefined()
    expect(entry.commands).toEqual([{ op: 'diagram.part.remove', node: 'm2' }])
  })

  it('tags an activation left open at the end of its lifeline (SQ-18)', () => {
    const reading: PictureReading = { points: [], places: [
      { node: 'b', kind: 'lifeline', box: { x: 280, y: 20, width: 40, height: 30 } },
      { node: 'b', kind: 'lifeline', box: { x: 292, y: 50, width: 16, height: 200 } }] }

    expect(openNotices(reading, activated(false))).toEqual([{ x: 308, y: 234, tone: 'warn',
      text: 'open — closes on a message Bank sends' }])
    expect(openNotices(reading, activated(true))).toEqual([])
  })
})
