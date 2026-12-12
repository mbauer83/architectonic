import { describe, expect, it } from 'vitest'
import { reachOf } from '../../../domain/diagramReading'
import { pictureReadingOf, registerPictureReading, type PictureReadingSource } from '../pictureReadings'

const source = (connections: readonly [string, string, string, string][]): PictureReadingSource => ({
  entities: [], undirected: new Set(['association']),
  connections: connections.map(([artifact_id, from, conn_type, to]) => ({ artifact_id, source: from, conn_type, target: to })),
})
const STATED = source([
  ['f1', 'receive', 'step-flow', 'decide'], ['l1', 'receive', 'step-in-lane', 'shop'],
  ['l2', 'pack', 'step-in-lane', 'shop'], ['a1', 'receive', 'association', 'pack'],
])

describe('what a reach walks on a picture', () => {
  it('is every relation the diagram states, where its type follows them all', () => {
    const read = pictureReadingOf('some-view', STATED, { reach: '', flow: true, follows: null })
    expect(read.relations.map((relation) => relation.id)).toEqual(['f1', 'l1', 'l2', 'a1'])
    expect(read.relations.find((relation) => relation.id === 'a1')?.directed).toBe(false)
    expect(read.ends.size).toBe(0)
  })

  it('is only the connection kinds the type says a reach follows', () => {
    const read = pictureReadingOf('some-flow', STATED, { reach: '', flow: true, follows: ['step-flow'] })
    expect(read.relations).toEqual([{ id: 'f1', source: 'receive', target: 'decide', directed: true }])
    // A step no longer reaches its lane, nor the other steps in it.
    expect(reachOf(['receive'], read.relations, { incoming: 'all', outgoing: 'all' }).outgoing).toEqual(['decide'])
  })

  it('is the type\'s own reading where its module declares one', () => {
    registerPictureReading('own-reading', () => ({
      relations: [{ id: 'x', source: 'a', target: 'b', directed: true }], ends: new Set(['b']),
    }))
    const read = pictureReadingOf('own-reading', STATED, { reach: '', flow: false, follows: null })
    expect(read.relations.map((relation) => relation.id)).toEqual(['x'])
    expect([...read.ends]).toEqual(['b'])
  })
})

describe('an element a walk does not pass', () => {
  const relations = [
    { id: 'r1', source: 'a', target: 'hub', directed: true }, { id: 'r2', source: 'hub', target: 'c', directed: true },
  ]

  it('is reached, and the walk goes no further from it', () => {
    const all = { incoming: 'all', outgoing: 'all' } as const
    expect(reachOf(['a'], relations, all).outgoing).toEqual(['hub', 'c'])
    expect(reachOf(['a'], relations, all, new Set(['hub'])).outgoing).toEqual(['hub'])
  })

  it('is still left by a walk that starts at it', () => {
    expect(reachOf(['hub'], relations, { incoming: 1, outgoing: 1 }, new Set(['hub'])))
      .toMatchObject({ incoming: ['a'], outgoing: ['c'] })
  })
})
