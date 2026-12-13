import { describe, expect, it } from 'vitest'
import { latestOnly } from './latestOnly'

describe('latestOnly', () => {
  it('keeps only the turn taken last', () => {
    const reads = latestOnly()
    const first = reads.begin()
    expect(first()).toBe(true)
    const second = reads.begin()
    expect(first()).toBe(false)
    expect(second()).toBe(true)
  })

  it('supersedes every turn taken so far', () => {
    const reads = latestOnly()
    const turn = reads.begin()
    reads.supersede()
    expect(turn()).toBe(false)
    expect(reads.begin()()).toBe(true)
  })

  it('keeps turns of separate instances apart', () => {
    const one = latestOnly()
    const other = latestOnly()
    const turn = one.begin()
    other.begin()
    expect(turn()).toBe(true)
  })
})
