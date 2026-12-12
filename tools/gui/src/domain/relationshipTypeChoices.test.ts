import { describe, expect, it } from 'vitest'
import type { OntologyPair } from './schemas/diagram-types'
import { refusalReason, relationshipTypeChoices } from './relationshipTypeChoices'

const pair = (over: Partial<OntologyPair> = {}): OntologyPair => ({
  source_type: 'a', target_type: 'b',
  connection_types: ['composition', 'serving', 'association'],
  symmetric: ['association'],
  relationship_kind_map: {},
  derivation: {
    direct: ['composition', 'association'],
    derived: [
      { connection_type: 'serving', storable: true, routes: ['a serving s + s serving b'] },
      { connection_type: 'flow', storable: false, routes: ['r1', 'r2', 'r3', 'r4', 'r5'] },
      { connection_type: 'access', storable: false, routes: [] },
    ],
  },
  ...over,
})

describe('relationshipTypeChoices', () => {
  it('offers what a model may store and marks the derived one with what it follows from', () => {
    const { offered } = relationshipTypeChoices(pair())
    expect(offered.map((c) => [c.type, c.derived])).toEqual([
      ['composition', false], ['serving', true], ['association', false],
    ])
    expect(offered[1]?.follows).toBe('a serving s + s serving b')
  })

  it('shows a derived type a model may not store apart, never among the offered', () => {
    const { offered, refused } = relationshipTypeChoices(pair())
    expect(refused.map((c) => c.type)).toEqual(['flow', 'access'])
    expect(offered.map((c) => c.type)).not.toContain('flow')
  })

  it('narrows both lists to the types the section is about', () => {
    const { offered, refused } = relationshipTypeChoices(pair(), (type) => type === 'association')
    expect(offered.map((c) => c.type)).toEqual(['association'])
    expect(refused).toEqual([])
  })

  it('names one route in a reason, without the prefix of the ontology, and counts the rest', () => {
    const [flow, access] = relationshipTypeChoices(pair()).refused
    expect(refusalReason(flow)).toContain('it follows from r1; or 4 other chains.')
    expect(refusalReason(access)).toBe('Derived, and not stored in the model. A diagram may draw it.')
    const prefixed = pair({ derivation: { direct: [], derived: [
      { connection_type: 'serving', storable: true, routes: ['a archimate-serving s + s archimate-serving b', 'x'] },
    ] } })
    expect(relationshipTypeChoices(prefixed).offered[1]?.follows).toBe('a serving s + s serving b; or 1 other chain')
  })
})
