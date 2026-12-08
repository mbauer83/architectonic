import { describe, expect, it } from 'vitest'
import { DEFAULT_REACH, reachOf } from '../domain/diagramReading'
import { registerSequenceElementMap } from '../ui/diagram-types/sequence/sequenceElementMapping'
import { resolveElementMap } from '../ui/lib/diagramViewerExtensions'
import { FakeElement, FakeSvgRoot, asSvgRoot } from '../ui/lib/__tests__/svgDomFakes'
import { mapContextOf, portableReadingFrom, readingRelations, withRelationsAsDrawn } from './portableReading'

/**
 * A sequence diagram in a portable file (B210): the server states each drawn message as the relation from the
 * lifeline sending it to the one receiving it, and carries only what the picture's map finds the arrows by.
 * The reader finds the arrows as the diagram page does, and paints them as the relations they are.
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
    { artifact_id: held('message', 'm1'), source: held('lifeline', 'a'), target: held('lifeline', 'b'), conn_type: 'message', directed: true, source_alias: 'a', target_alias: 'b' },
  ],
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
  registerSequenceElementMap()
  const reading = portableReadingFrom(data)
  const relations = readingRelations(reading)
  const { nodes, edges } = withRelationsAsDrawn(
    resolveElementMap('sequence', asSvgRoot(picture()), mapContextOf(reading)), relations,
  )

  it('finds the lifelines as elements and a message with both ends as the relation it is', () => {
    expect([...nodes.keys()].sort()).toEqual([held('lifeline', 'a'), held('lifeline', 'b'), held('message', 'm2')])
    expect([...edges.keys()]).toEqual([held('message', 'm1')])
  })

  it('reaches the receiving lifeline from the sender along the message', () => {
    const reached = reachOf([held('lifeline', 'a')], relations, DEFAULT_REACH)

    expect(reached.outgoing).toEqual([held('lifeline', 'b')])
    expect([...reached.relations]).toEqual([held('message', 'm1')])
  })
})

describe('the drawn element map', () => {
  it('keeps every element that is not a relation, and moves each that is', () => {
    const moved = withRelationsAsDrawn(
      { nodes: new Map([['n', 1], ['r', 2]]), edges: new Map([['e', 3]]) },
      [{ id: 'r', source: 'n', target: 'n', directed: true }],
    )

    expect([...moved.nodes]).toEqual([['n', 1]])
    expect([...moved.edges]).toEqual([['e', 3], ['r', 2]])
  })
})
