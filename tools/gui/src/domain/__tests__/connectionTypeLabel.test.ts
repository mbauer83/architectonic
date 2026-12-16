import { describe, expect, it } from 'vitest'
import { connectionTypeLabel } from '../connectionTypeLabel'
import { entityTypeLabel } from '../entityTypeLabel'

describe('connectionTypeLabel', () => {
  it('names an ArchiMate relation by the words the ontology declares', () => {
    expect(connectionTypeLabel('archimate-serving')).toBe('serving')
  })

  it('names a data-type relation by its own words, without the notation namespace', () => {
    expect(['dt-association', 'dt-aggregation', 'dt-composition', 'dt-generalization', 'dt-dependency']
      .map(connectionTypeLabel)).toEqual(['association', 'aggregation', 'composition', 'generalization', 'dependency'])
  })

  it('leaves a type the ontology gives no words alone', () => {
    expect(connectionTypeLabel('c4-uses')).toBe('c4-uses')
  })
})

describe('entityTypeLabel', () => {
  it('reads a type id in words', () => {
    expect(entityTypeLabel('application-interface')).toBe('application interface')
  })

  it('takes the label the ontology declares where the id is not what a reader calls it', () => {
    expect(entityTypeLabel('value-stream')).toBe('Value Stream (Stage)')
  })

  it('reads a type only a diagram declares as its id in words', () => {
    expect(entityTypeLabel('association-node')).toBe('association node')
  })
})
