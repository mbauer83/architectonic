import { describe, expect, it } from 'vitest'
import { reachOf, type Reach } from '../../../../domain/diagramReading'
import type { PictureReadingSource } from '../../../lib/pictureReadings'
import { sequenceReading } from '../sequenceReading'

/**
 * author -> api: m1 submit · api -> store: m2 save · store -> api: m3 saved (reply) · api -> bus: m4 announce
 * (async) · api -> author: m5 done (reply) · author -> api: m6 again · a return, which states no ends.
 */
const MESSAGES: readonly [string, string, string | null, string | null][] = [
  ['m1', 'sync', 'author', 'api'], ['m2', 'sync', 'api', 'store'], ['m3', 'reply', 'store', 'api'],
  ['m4', 'async', 'api', 'bus'], ['m5', 'reply', 'api', 'author'], ['m6', 'sync', 'author', 'api'],
  ['m7', 'return', null, null],
]
const id = (local: string) => `SEQ@1.x#${local}`
const SOURCE: PictureReadingSource = {
  undirected: new Set(),
  entities: [
    ...['author', 'api', 'store', 'bus'].map((local) => ({ artifact_id: id(local), artifact_type: 'lifeline', display_alias: local })),
    ...MESSAGES.map(([local]) => ({ artifact_id: id(local), artifact_type: 'message', display_alias: local })),
  ],
  connections: MESSAGES.flatMap(([local, , sender, receiver]) => [
    ...(sender ? [{ artifact_id: `${local}-from`, source: id(local), target: id(sender), conn_type: 'seq-from' }] : []),
    ...(receiver ? [{ artifact_id: `${local}-to`, source: id(local), target: id(receiver), conn_type: 'seq-to' }] : []),
  ]),
  diagramEntities: { message: MESSAGES.map(([local, arrow]) => ({ id: local, label: local, arrow })) },
}

const reached = (from: string, reach: Reach) => {
  const read = sequenceReading(SOURCE, null)
  const result = reachOf([id(from)], read.relations, reach, read.ends)
  const local = (ids: readonly string[]) => ids.map((one) => one.split('#')[1])
  return { incoming: local(result.incoming), outgoing: local(result.outgoing) }
}

describe('reading a sequence', () => {
  it('from a lifeline: the messages it sends are outgoing, the ones it receives incoming', () => {
    expect(reached('api', { incoming: 1, outgoing: 1 })).toEqual({
      incoming: ['m1', 'm3', 'm6'], outgoing: ['m2', 'm4', 'm5'],
    })
  })

  it('from a message: its receiver and what the receiver sends while the message keeps it active', () => {
    // m1 activates api until api replies with m5: m2, m4 and the reply itself. m6 comes after and is not set off.
    expect(reached('m1', { incoming: 0, outgoing: 1 }).outgoing).toEqual(['api', 'm2', 'm4', 'm5'])
    // m2 activates store until it replies.
    expect(reached('m2', { incoming: 0, outgoing: 1 }).outgoing).toEqual(['store', 'm3'])
  })

  it('from a message, incoming: its sender and the message that had made the sender active', () => {
    expect(reached('m3', { incoming: 1, outgoing: 0 }).incoming).toEqual(['store', 'm2'])
    expect(reached('m3', { incoming: 2, outgoing: 0 }).incoming).toEqual(['store', 'm2', 'api', 'm1'])
  })

  it('never passes through a lifeline to everything it ever sends', () => {
    // All the way out from m2: store, its reply — and not api's later messages by way of api.
    expect(reached('m2', { incoming: 0, outgoing: 'all' }).outgoing).toEqual(['store', 'm3', 'api'])
  })

  it('follows activations step by step', () => {
    expect(reached('author', { incoming: 0, outgoing: 2 }).outgoing).toEqual(['m1', 'm6', 'api', 'm2', 'm4', 'm5'])
  })

  it('a message sent after the reply that closed an activation is set off by nothing', () => {
    expect(reached('m6', { incoming: 1, outgoing: 0 }).incoming).toEqual(['author'])
  })

  it('a return states no ends, so it is drawn and leads nowhere', () => {
    expect(reached('m7', { incoming: 'all', outgoing: 'all' })).toEqual({ incoming: [], outgoing: [] })
  })
})
