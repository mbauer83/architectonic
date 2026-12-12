import { describe, expect, it } from 'vitest'
import { counted } from '../countedNoun'

describe('a count with its noun', () => {
  it('is singular for one and plural for every other count, none included', () => {
    expect([0, 1, 2].map((count) => counted(count, 'change'))).toEqual(['0 changes', '1 change', '2 changes'])
  })

  it('takes the plural it is given where adding an s does not make one', () => {
    expect([1, 3].map((count) => counted(count, 'entity', 'entities'))).toEqual(['1 entity', '3 entities'])
  })
})
