import { describe, expect, it } from 'vitest'
import { lineDiff } from './lineDiff'

describe('two texts compared by line', () => {
  it('keeps the common lines and says which were removed and added', () => {
    expect(lineDiff('a\nb\nc', 'a\nx\nc\nd')).toEqual([
      { kind: 'same', line: 'a' }, { kind: 'removed', line: 'b' }, { kind: 'added', line: 'x' },
      { kind: 'same', line: 'c' }, { kind: 'added', line: 'd' },
    ])
  })

  it('finds nothing to change between equal texts', () => {
    expect(lineDiff('p\nq', 'p\nq').every((change) => change.kind === 'same')).toBe(true)
  })
})
