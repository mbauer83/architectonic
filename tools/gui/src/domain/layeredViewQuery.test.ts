import { describe, expect, it } from 'vitest'
import { buildLayeredViewQuery, selectsRoots } from './layeredViewQuery'
import { mkCondition, mkGroup, literalValue } from './viewpointCriteria'
import { queryToMapping } from './viewpointCriteriaSerialization'

describe('buildLayeredViewQuery', () => {
  it('builds an id-in-list root selection with a derived neighbor inclusion and both-traversal connections', () => {
    const neighborCriteria = mkGroup('entity')
    neighborCriteria.children = [{ ...mkCondition('domain', 'eq'), value: literalValue('technology') }]
    const query = buildLayeredViewQuery({
      rootEntityIds: ['ENT@a', 'ENT@b'],
      rootCriteria: null,
      neighborCriteria,
      includePotential: false,
      maxHops: 3,
    })
    const mapped = queryToMapping(query)
    expect(mapped.entity_criteria).toEqual({
      kind: 'group', conjunction: 'and',
      children: [{ kind: 'condition', attribute: 'id', comparator: 'in', value: ['ENT@a', 'ENT@b'] }],
    })
    expect(mapped.include_connected).toEqual([{
      neighbor_criteria: { kind: 'group', conjunction: 'and', children: [{ kind: 'condition', attribute: 'domain', comparator: 'eq', value: 'technology' }] },
      traversal: 'derived', max_hops: 3,
    }])
    expect(mapped.connections).toEqual({ traversal: 'both', max_hops: 3 })
  })

  it('prefers rootCriteria over rootEntityIds when both are given', () => {
    const rootCriteria = mkGroup('entity')
    rootCriteria.children = [{ ...mkCondition('type', 'eq'), value: literalValue('business-process') }]
    const query = buildLayeredViewQuery({
      rootEntityIds: ['ENT@ignored'],
      rootCriteria,
      neighborCriteria: mkGroup('entity'),
      includePotential: true,
      maxHops: 2,
    })
    const mapped = queryToMapping(query)
    expect(mapped.entity_criteria).toEqual({
      kind: 'group', conjunction: 'and', children: [{ kind: 'condition', attribute: 'type', comparator: 'eq', value: 'business-process' }],
    })
    expect(mapped.connections).toEqual({ traversal: 'both', include_potential: true, max_hops: 2 })
  })
})

describe('selectsRoots', () => {
  const condition = () => ({ ...mkCondition('type', 'eq'), value: literalValue('process') })

  it('selects nothing by empty criteria, which would otherwise start from every element', () => {
    expect(selectsRoots({ rootEntityIds: [], rootCriteria: mkGroup('entity') })).toBe(false)
  })

  it('selects nothing by criteria whose only groups are empty, at any depth', () => {
    const outer = mkGroup('entity')
    const inner = mkGroup('entity', 'or')
    inner.children = [mkGroup('entity')]
    outer.children = [inner]
    expect(selectsRoots({ rootEntityIds: [], rootCriteria: outer })).toBe(false)
  })

  it('selects by criteria that state a condition, nested or not', () => {
    const flat = mkGroup('entity')
    flat.children = [condition()]
    expect(selectsRoots({ rootEntityIds: [], rootCriteria: flat })).toBe(true)
    const outer = mkGroup('entity')
    const inner = mkGroup('entity', 'or')
    inner.children = [condition()]
    outer.children = [inner]
    expect(selectsRoots({ rootEntityIds: [], rootCriteria: outer })).toBe(true)
  })

  it('selects by picked elements only when there are some, and criteria take precedence over them', () => {
    expect(selectsRoots({ rootEntityIds: [], rootCriteria: null })).toBe(false)
    expect(selectsRoots({ rootEntityIds: ['ENT@a'], rootCriteria: null })).toBe(true)
    expect(selectsRoots({ rootEntityIds: ['ENT@a'], rootCriteria: mkGroup('entity') })).toBe(false)
  })
})
