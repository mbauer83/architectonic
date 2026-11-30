import { describe, expect, it } from 'vitest'
import { maskChangeWords } from './maskChangeWords'

const cell = (subject: string, kind: string, action: 'read' | 'write', space: string | null = null) =>
  ({ subject, repository: 'ENG', space, kind, type: '', action })

describe('a preview in words', () => {
  it('groups each person’s cells by place and by what they may do', () => {
    expect(maskChangeWords([
      cell('lea', 'entity', 'read'), cell('lea', 'entity', 'write'), cell('lea', 'diagram', 'read'),
      cell('lea', 'diagram', 'write'), cell('lea', 'document', 'read'), cell('tom', 'entity', 'write', 'storefront'),
    ])).toEqual([
      { subject: 'lea', phrases: ['read and write Entities, Diagrams in ENG', 'read Documents in ENG'] },
      { subject: 'tom', phrases: ['write Entities in storefront'] },
    ])
  })
})
