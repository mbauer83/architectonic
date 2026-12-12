import { describe, expect, it } from 'vitest'
import { DEFAULT_REACH, reachOf } from '../domain/diagramReading'
import { FakeElement, FakeSvgRoot, asSvgRoot } from '../ui/lib/__tests__/svgDomFakes'
import { portableReadingFrom, readPortablePicture } from './portableReading'

/**
 * A sequence diagram in a portable file (B210), read as the diagram page reads it (`sequenceReading`): the file
 * carries each message's placements on its lifelines (`seq-from`, `seq-to`) and the reading its type offers, so
 * a lifeline reaches the messages it sends and receives, a message is an element of the picture, and no flow is
 * offered.
 */
const held = (kind: string, id: string): string => `SEQ@1.x.flow#${kind}/${id}`

const data = JSON.stringify({
  diagram_id: 'SEQ@1.x.flow', diagram_name: 'Flow', diagram_type: 'sequence', classification: null,
  stamp: { exported_at: '2026-12-09T10:00:00Z', source: 'ENG', product_version: '0.14.0', exported_by: null, decision_entry: null },
  elements: [
    { artifact_id: held('lifeline', 'a'), name: 'Caller', artifact_type: 'lifeline', summary: '', attributes: {}, display_alias: 'a' },
    { artifact_id: held('lifeline', 'b'), name: 'Service', artifact_type: 'lifeline', summary: '', attributes: {}, display_alias: 'b' },
    { artifact_id: held('message', 'm1'), name: 'ask', artifact_type: 'message', summary: '', attributes: {}, display_alias: 'm1' },
    { artifact_id: held('message', 'm2'), name: 'lost', artifact_type: 'message', summary: '', attributes: {}, display_alias: 'm2' },
  ],
  relations: [
    { artifact_id: held('conn', 'c1'), source: held('message', 'm1'), target: held('lifeline', 'a'), conn_type: 'seq-from', directed: true, source_alias: 'm1', target_alias: 'a' },
    { artifact_id: held('conn', 'c2'), source: held('message', 'm1'), target: held('lifeline', 'b'), conn_type: 'seq-to', directed: true, source_alias: 'm1', target_alias: 'b' },
    { artifact_id: held('conn', 'c3'), source: held('message', 'm2'), target: held('lifeline', 'b'), conn_type: 'seq-from', directed: true, source_alias: 'm2', target_alias: 'b' },
    { artifact_id: held('message', 'm1'), source: held('lifeline', 'a'), target: held('lifeline', 'b'), conn_type: 'message', directed: true, source_alias: 'a', target_alias: 'b' },
  ],
  reading: { reach: 'From a lifeline, reach follows the messages it sends and receives.', flow: false, follows: null },
  diagram_entities: {
    lifeline: [{ id: 'a' }, { id: 'b' }],
    message: [{ id: 'm1' }, { id: 'm2', arrow: 'lost' }],
    _connections: [
      { id: 'c1', conn_type: 'seq-from', source: 'm1', target: 'a' },
      { id: 'c2', conn_type: 'seq-to', source: 'm1', target: 'b' },
      { id: 'c3', conn_type: 'seq-from', source: 'm2', target: 'b' },
    ],
  },
})

const picture = (): FakeSvgRoot => {
  const root = new FakeSvgRoot()
  for (const alias of ['a', 'b']) {
    const g = root.appendChild(new FakeElement('g'))
    g.setAttribute('class', 'participant participant-head')
    g.setAttribute('data-qualified-name', alias)
  }
  for (let i = 0; i < 2; i += 1) root.appendChild(new FakeElement('g')).setAttribute('class', 'message')
  return root
}

describe('a sequence diagram read from a portable file', () => {
  const reading = portableReadingFrom(data)
  const { nodes, relations, ends } = readPortablePicture(asSvgRoot(picture()), reading)

  it('finds the lifelines and each drawn message as elements, as the page does', () => {
    expect([...nodes.keys()].sort()).toEqual(
      [held('lifeline', 'a'), held('lifeline', 'b'), held('message', 'm1'), held('message', 'm2')].sort(),
    )
  })

  it('reaches from a lifeline the message it sends, and from that message the lifeline it arrives at', () => {
    expect(reachOf([held('lifeline', 'a')], relations, DEFAULT_REACH, ends).outgoing).toEqual([held('message', 'm1')])
    expect(reachOf([held('message', 'm1')], relations, { incoming: 0, outgoing: 1 }, ends).outgoing)
      .toEqual([held('lifeline', 'b')])
  })

  it('does not go on through a lifeline to everything it ever sends', () => {
    const onward = reachOf([held('message', 'm1')], relations, { incoming: 0, outgoing: 'all' }, ends).outgoing
    expect(onward).not.toContain(held('message', 'm2'))
  })

  it('reaches a lost message from the lifeline that sends it, though it arrives nowhere', () => {
    expect(reachOf([held('lifeline', 'b')], relations, DEFAULT_REACH, ends).outgoing).toEqual([held('message', 'm2')])
  })
})
